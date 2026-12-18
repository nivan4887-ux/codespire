"""Deterministic weighted job matching engine with role-category calibration.

Scoring Breakdown (Total = 0-100 suitability score — NOT hiring probability):
- Technical skills match:     45 points
    Separates technical skills from soft skills so generic soft skills (e.g. Communication)
    can never dominate matching or inflate unrelated roles.
- Soft skills match:           5 points
- Experience compatibility:   20 points
- Role & category alignment:  15 points
    Explicitly classifies candidate target role category vs job title category.
    Unrelated category mismatches (e.g. engineering vs sales/marketing/finance) receive
    a transparent penalty and cannot be ranked High Priority.
- Location & type fit:        10 points (6 location + 4 employment type)
- Education alignment:         5 points
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

from app.utils.file_parser import extract_skills_from_text, merge_unique_skills

SOFT_SKILLS: set[str] = {"communication", "agile"}

_ROLE_CATEGORY_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "sales",
        re.compile(
            r"\b(account executive|sales|bdr|sdr|business development|revenue|partnerships|commercial)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "marketing",
        re.compile(
            r"\b(marketing|brand|communications|content strategist|growth manager|pr manager|seo|demand gen)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "finance",
        re.compile(
            r"\b(accountant|accounting|finance|financial analyst|fp&a|treasury|controller|audit|tax)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "hr",
        re.compile(
            r"\b(recruiter|recruiting|talent acquisition|human resources|people partner|hrbp)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "data_ai",
        re.compile(
            r"\b(data scientist|data engineer|machine learning|ml engineer|ai engineer|analytics engineer|nlp|llm)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "product_design",
        re.compile(
            r"\b(product designer|ux designer|ui/ux|product manager|design systems)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "engineering",
        re.compile(
            r"\b(software|engineer|developer|frontend|front-end|front end|backend|back-end|back end|"
            r"full[\s-]?stack|fullstack|web|react|python|node|devops|sre|platform|mobile|ios|android|qa|sdet)\b",
            re.IGNORECASE,
        ),
    ),
]

_TECHNICAL_CATEGORIES = {"engineering", "data_ai"}
_NON_TECHNICAL_BUSINESS_CATEGORIES = {"sales", "marketing", "finance", "hr"}

_DEGREE_RANK: dict[str, int] = {
    "phd": 4, "doctorate": 4, "ph.d": 4,
    "master": 3, "m.s": 3, "ms ": 3, "m.tech": 3, "mba": 3, "msc": 3,
    "bachelor": 2, "b.s": 2, "b.tech": 2, "b.e": 2, "bsc": 2, "undergraduate": 2,
    "associate": 1, "diploma": 1,
}

_STOP_WORDS = {
    "a", "an", "the", "and", "or", "of", "for", "in", "to", "with", "at", "by", "on",
    "senior", "junior", "mid", "level", "lead", "staff", "principal", "ii", "iii", "i",
}


def detect_role_category(text: str) -> str:
    """Classify a job title or preferred role string into a high-level category."""
    if not text:
        return "general"
    for category, pattern in _ROLE_CATEGORY_PATTERNS:
        if pattern.search(text):
            return category
    return "general"


def _tokenize_role(text: str) -> set[str]:
    tokens = re.findall(r"[a-z0-9]+", (text or "").lower())
    return {t for t in tokens if t not in _STOP_WORDS and len(t) > 1}


def _detect_required_years(text: str) -> float | None:
    patterns = [
        r"(\d+)\s*\+\s*years?\s+(?:of\s+)?experience",
        r"minimum\s+(?:of\s+)?(\d+)\s+years?",
        r"at\s+least\s+(\d+)\s+years?",
        r"(\d+)\s*-\s*\d+\s*years?\s+(?:of\s+)?experience",
        r"(\d+)\s+years?\s+(?:of\s+)?(?:relevant|professional|hands-on)?\s*experience",
    ]
    found: list[int] = []
    lowered = (text or "").lower()
    for pattern in patterns:
        for match in re.finditer(pattern, lowered):
            years = int(match.group(1))
            if 0 < years <= 20:
                found.append(years)
    return float(min(found)) if found else None


def _detect_degree_level(text: str) -> tuple[int, str]:
    lowered = f" {(text or '').lower()} "
    best_rank = 0
    best_label = ""
    for keyword, rank in _DEGREE_RANK.items():
        if keyword in lowered and rank > best_rank:
            best_rank = rank
            if rank == 4:
                best_label = "PhD/Doctorate"
            elif rank == 3:
                best_label = "Master's"
            elif rank == 2:
                best_label = "Bachelor's"
            else:
                best_label = "Associate/Diploma"
    return best_rank, best_label


def _extract_job_skills(job: dict[str, Any]) -> list[str]:
    requirements = job.get("requirements") or []
    req_text = "\n".join(str(item) for item in requirements)
    combined = f"{job.get('title', '')}\n{req_text}\n{job.get('description', '')}"
    catalog_skills = extract_skills_from_text(combined)

    explicit_short: list[str] = []
    for item in requirements:
        text = str(item).strip()
        if 1 <= len(text.split()) <= 3 and len(text) <= 30 and not text.endswith("."):
            explicit_short.append(text)

    if catalog_skills:
        return catalog_skills
    return merge_unique_skills(explicit_short)


def _compute_freshness_factor(posted_at: Any) -> float:
    if not isinstance(posted_at, datetime):
        return 0.5
    dt = posted_at if posted_at.tzinfo else posted_at.replace(tzinfo=timezone.utc)
    age_hours = max(0.0, (datetime.now(timezone.utc) - dt).total_seconds() / 3600.0)
    if age_hours <= 24:
        return 1.0
    if age_hours <= 72:
        return 0.75
    if age_hours <= 168:
        return 0.45
    return 0.2


def _evaluate_hard_eligibility(
    profile: dict[str, Any],
    job: dict[str, Any],
    required_years: float | None,
    user_years: float,
    req_edu_rank: int,
    user_edu_rank: int,
) -> tuple[bool, list[str]]:
    disqualifiers: list[str] = []
    job_text = f"{' '.join(job.get('requirements') or [])}\n{job.get('description', '')}".lower()

    eligibility_answers = profile.get("eligibility_answers") or {}
    requires_sponsorship = eligibility_answers.get("requires_sponsorship")
    no_sponsorship = bool(
        re.search(
            r"\b(no\s+sponsorship|unable\s+to\s+sponsor|cannot\s+sponsor|without\s+sponsorship|do\s+not\s+sponsor)\b",
            job_text,
        )
    )
    if requires_sponsorship is True and no_sponsorship:
        disqualifiers.append("Job indicates visa sponsorship is unavailable.")

    willing_to_relocate = eligibility_answers.get("willing_to_relocate")
    job_loc = str(job.get("location") or "").lower()
    pref_locs = [l.lower().strip() for l in (profile.get("preferred_locations") or []) if l.strip()]
    strict_onsite = ("on-site" in job_text or "onsite" in job_text) and "remote" not in job_loc
    if (
        willing_to_relocate is False
        and strict_onsite
        and pref_locs
        and not any(p in job_loc or job_loc in p for p in pref_locs if p != "remote")
    ):
        disqualifiers.append(
            f"Mandatory on-site role in '{job.get('location', 'unspecified')}' conflicts with non-relocation preference."
        )

    if (
        required_years is not None
        and user_years + 3.0 <= required_years
        and re.search(r"\b(minimum|at least|must have|required)\b", job_text)
    ):
        disqualifiers.append(
            f"Mandatory experience floor appears to be {required_years:g}+ years (profile lists {user_years:g} years)."
        )

    if (
        req_edu_rank == 4
        and 0 < user_edu_rank < 3
        and re.search(r"\b(phd|doctorate)\s+(required|mandatory|must have)\b", job_text)
    ):
        disqualifiers.append("Job explicitly requires a PhD/Doctorate degree.")

    return len(disqualifiers) == 0, disqualifiers


def compute_deterministic_match(
    profile: dict[str, Any] | None,
    resume_skills: list[str],
    resume_text: str,
    job: dict[str, Any],
) -> dict[str, Any]:
    """Compute a calibrated, transparent match score (0-100), eligibility, and priority tier."""
    profile = profile or {}
    warnings: list[str] = []

    profile_skills = profile.get("skills") or []
    text_derived_skills = extract_skills_from_text(resume_text) if resume_text else []
    user_skills = merge_unique_skills(profile_skills, resume_skills, text_derived_skills)
    user_skill_map = {s.lower(): s for s in user_skills}

    job_skills = _extract_job_skills(job)
    matched_skills: list[str] = []
    missing_skills: list[str] = []

    tech_job_skills = [s for s in job_skills if s.lower() not in SOFT_SKILLS]
    soft_job_skills = [s for s in job_skills if s.lower() in SOFT_SKILLS]

    tech_matched: list[str] = []
    soft_matched: list[str] = []

    for req_skill in job_skills:
        if req_skill.lower() in user_skill_map:
            matched_skills.append(req_skill)
            if req_skill.lower() in SOFT_SKILLS:
                soft_matched.append(req_skill)
            else:
                tech_matched.append(req_skill)
        else:
            missing_skills.append(req_skill)

    # Technical skills: 45 pts (never dominated by soft skills)
    if tech_job_skills:
        tech_score = 45.0 * (len(tech_matched) / len(tech_job_skills))
    else:
        # Neutral modest baseline when no technical skills are stated in the job posting.
        tech_score = 12.0 if user_skills else 8.0

    # Soft skills: capped strictly at 5 pts
    if soft_job_skills:
        soft_score = 5.0 * (len(soft_matched) / len(soft_job_skills))
    else:
        soft_score = 2.5

    # --- Role & category alignment (15 points + mismatch penalty) ---
    preferred_roles = profile.get("preferred_roles") or []
    job_title = str(job.get("title") or "")
    job_title_lower = job_title.lower()
    job_tokens = _tokenize_role(job_title)
    job_category = detect_role_category(job_title)

    user_categories = {detect_role_category(r) for r in preferred_roles if r.strip()}
    user_categories.discard("general")

    role_score = 0.0
    if not preferred_roles:
        role_score = 7.5
    else:
        best_role_ratio = 0.0
        for role in preferred_roles:
            role_lower = role.lower().strip()
            if not role_lower:
                continue
            if role_lower in job_title_lower or job_title_lower in role_lower:
                best_role_ratio = 1.0
                break
            role_tokens = _tokenize_role(role)
            if role_tokens and job_tokens:
                overlap = len(role_tokens & job_tokens) / len(role_tokens | job_tokens)
                best_role_ratio = max(best_role_ratio, overlap)
        # Boost slightly when same category even if title phrasing differs (e.g. Full-Stack vs Software Engineer)
        if best_role_ratio < 0.5 and job_category in user_categories and job_category != "general":
            best_role_ratio = max(best_role_ratio, 0.55)
        role_score = 15.0 * best_role_ratio

    category_mismatch = False
    category_penalty = 0.0
    if (
        user_categories
        and job_category != "general"
        and job_category not in user_categories
        and (
            (bool(user_categories & _TECHNICAL_CATEGORIES) and job_category in _NON_TECHNICAL_BUSINESS_CATEGORIES)
            or (bool(user_categories & _NON_TECHNICAL_BUSINESS_CATEGORIES) and job_category in _TECHNICAL_CATEGORIES)
        )
    ):
        category_mismatch = True
        category_penalty = 25.0
        warnings.append(
            f"Role category mismatch: job appears to be '{job_category.replace('_', ' ')}' "
            f"while your profile targets {', '.join(sorted(c.replace('_', ' ') for c in user_categories))}."
        )

    # --- Experience compatibility (20 points) ---
    job_full_text = f"{' '.join(job.get('requirements') or [])}\n{job.get('description', '')}"
    required_years = _detect_required_years(job_full_text)
    user_years = float(profile.get("experience_years") or 0.0)

    if required_years is None:
        exp_score = 20.0 if user_years >= 1 else 15.0
        exp_compat = "Compatible (no specific minimum years stated)"
    elif user_years >= required_years:
        exp_score = 20.0
        exp_compat = f"Strong fit ({user_years:g} yrs vs {required_years:g}+ yrs required)"
    else:
        gap = required_years - user_years
        ratio = max(0.0, user_years / required_years) if required_years > 0 else 1.0
        exp_score = round(20.0 * ratio, 2)
        exp_compat = f"Below requirement ({user_years:g} yrs vs {required_years:g}+ yrs required)"
        if gap >= 1.0:
            warnings.append(
                f"Experience gap: job mentions {required_years:g}+ years; profile lists {user_years:g} years."
            )

    # --- Location & employment type compatibility (10 points) ---
    preferred_locations = [loc.lower().strip() for loc in (profile.get("preferred_locations") or []) if loc.strip()]
    job_location = str(job.get("location") or "").lower()
    loc_score = 0.0
    if not preferred_locations:
        loc_score = 4.0
    else:
        job_is_remote = "remote" in job_location
        matched_loc = any(
            (pref == "remote" and job_is_remote) or (pref in job_location or job_location in pref)
            for pref in preferred_locations
        )
        if matched_loc:
            loc_score = 6.0
        elif job_is_remote:
            loc_score = 4.0
        else:
            loc_score = 1.0
            warnings.append(
                f"Location preference mismatch: job is in '{job.get('location', 'Unspecified')}'."
            )

    pref_emp = str(profile.get("employment_type") or "").strip().lower()
    job_emp = str(job.get("employment_type") or "").strip().lower()
    if not pref_emp or not job_emp:
        emp_score = 2.5
    elif pref_emp == job_emp or pref_emp in job_emp or job_emp in pref_emp:
        emp_score = 4.0
    else:
        emp_score = 1.0
        warnings.append(
            f"Employment type mismatch: job is '{job.get('employment_type')}', preferred is '{profile.get('employment_type')}'."
        )

    # --- Education alignment (5 points) ---
    req_edu_rank, req_edu_label = _detect_degree_level(job_full_text)
    user_edu_text = f"{profile.get('education', '')} {profile.get('degree', '')}"
    user_edu_rank, user_edu_label = _detect_degree_level(user_edu_text)
    if req_edu_rank == 0 or user_edu_rank >= req_edu_rank:
        edu_score = 5.0
    elif user_edu_rank > 0:
        edu_score = 2.5
        warnings.append(
            f"Education note: job mentions {req_edu_label} degree; profile lists {user_edu_label}."
        )
    else:
        edu_score = 2.0
        warnings.append(
            f"Education note: job mentions {req_edu_label} degree; please confirm your education in profile."
        )

    if not user_skills:
        warnings.append("Add technical skills to your profile or upload a resume to improve match accuracy.")
    if job.get("is_demo"):
        warnings.append("Demo job listing for demonstration purposes only — automated submission disabled.")

    raw_total = tech_score + soft_score + exp_score + role_score + loc_score + emp_score + edu_score - category_penalty
    total_score = round(min(100.0, max(0.0, raw_total)), 1)

    hard_eligibility_passed, disqualifiers = _evaluate_hard_eligibility(
        profile=profile,
        job=job,
        required_years=required_years,
        user_years=user_years,
        req_edu_rank=req_edu_rank,
        user_edu_rank=user_edu_rank,
    )

    freshness = _compute_freshness_factor(job.get("posted_at") or job.get("first_seen_at"))
    elig_bonus = (
        10.0
        if (hard_eligibility_passed and not category_mismatch and not warnings)
        else (5.0 if (hard_eligibility_passed and not category_mismatch) else 0.0)
    )
    priority_score = round(min(100.0, max(0.0, 0.75 * total_score + 15.0 * freshness + elig_bonus)), 1)

    # Unrelated role categories can NEVER receive High Priority.
    if hard_eligibility_passed and not category_mismatch and total_score >= 70.0:
        priority_tier = "High Priority"
    elif hard_eligibility_passed and not category_mismatch and total_score >= 45.0:
        priority_tier = "Good Match"
    else:
        priority_tier = "Low Match"

    breakdown = {
        "skills": round(tech_score + soft_score, 1),
        "technical_skills": round(tech_score, 1),
        "soft_skills": round(soft_score, 1),
        "experience": round(exp_score, 1),
        "role_alignment": round(role_score, 1),
        "location": round(loc_score, 1),
        "employment_type": round(emp_score, 1),
        "education": round(edu_score, 1),
        "category_penalty": round(-category_penalty, 1) if category_penalty else 0.0,
    }

    explanation = _build_explanation(
        job=job,
        total_score=total_score,
        matched_skills=matched_skills,
        missing_skills=missing_skills,
        exp_compat=exp_compat,
        priority_tier=priority_tier,
        disqualifiers=disqualifiers,
        category_mismatch=category_mismatch,
        job_category=job_category,
    )

    return {
        "match_score": total_score,
        "matched_skills": matched_skills,
        "missing_skills": missing_skills,
        "experience_compatibility": exp_compat,
        "explanation": explanation,
        "eligibility_warnings": warnings,
        "hard_eligibility_passed": hard_eligibility_passed,
        "disqualifiers": disqualifiers,
        "priority_score": priority_score,
        "priority_tier": priority_tier,
        "job_category": job_category,
        "category_mismatch": category_mismatch,
        "score_breakdown": breakdown,
        "matching_mode": "deterministic",
    }


def _build_explanation(
    job: dict[str, Any],
    total_score: float,
    matched_skills: list[str],
    missing_skills: list[str],
    exp_compat: str,
    priority_tier: str,
    disqualifiers: list[str],
    category_mismatch: bool,
    job_category: str,
) -> str:
    title = job.get("title", "this role")
    company = job.get("company", "the employer")

    parts = [f"{total_score:.1f}% suitability score ({priority_tier}) for {title} at {company}."]
    if category_mismatch:
        parts.append(f"Penalized because this is a {job_category.replace('_', ' ')} role outside your target category.")
    if matched_skills:
        parts.append(f"Matched skills include {', '.join(matched_skills[:6])}.")
    if missing_skills:
        parts.append(f"Skills to strengthen or highlight: {', '.join(missing_skills[:5])}.")
    parts.append(f"Experience assessment: {exp_compat}.")
    if disqualifiers:
        parts.append(f"Eligibility note: {disqualifiers[0]}")
    return " ".join(parts)
