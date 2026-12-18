"""Evidence-based resume profile extraction with confidence metadata.

Strict rules:
- Never invent a name, graduation year, experience duration, degree, university, or skill.
- Separate extracted facts from role suggestions.
- Never silently overwrite the user's account email when a resume lists a different address.
"""

from __future__ import annotations

import re
from typing import Any

from app.utils.file_parser import extract_skills_from_text
from app.utils.scoring import SOFT_SKILLS

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")
PHONE_RE = re.compile(r"(?:\+?\d{1,3}[\s.\-]?)?(?:\(?\d{2,5}\)?[\s.\-]?)\d{3,5}[\s.\-]?\d{0,4}\b")
EXP_YEARS_RE = re.compile(r"\b(\d+(?:\.\d+)?)\+?\s*(?:years?|yrs?)\s+(?:of\s+)?(?:experience|work|professional|hands-on)\b", re.I)
GRAD_YEAR_RE = re.compile(r"\b(19[7-9]\d|20[0-3]\d)\b")

DEGREE_PATTERNS: list[tuple[str, str]] = [
    (r"\b(ph\.?d\.?|doctorate)\b", "Doctorate / PhD"),
    (r"\b(m\.?tech|master(?:'s)?\s+of\s+science|m\.?s\.?\b|mca\b|mba\b|m\.?sc\.?)\b", "Graduate / Master's"),
    (r"\b(b\.?tech|b\.?e\.?\b|bachelor(?:'s)?\s+of\s+(?:science|engineering|technology|arts)|b\.?s\.?\b|bca\b|b\.?sc\.?)\b", "Undergraduate"),
    (r"\b(associate\s+degree|diploma)\b", "Associate"),
]

SECTION_HEADERS = {
    "education": re.compile(r"^\s*(?:education|academic(?:\s+background)?)\s*:?\s*$", re.I),
    "experience": re.compile(r"^\s*(?:(?:work\s+)?experience|employment(?:\s+history)?|professional\s+experience)\s*:?\s*$", re.I),
    "internships": re.compile(r"^\s*(?:internships?|industrial\s+training)\s*:?\s*$", re.I),
    "projects": re.compile(r"^\s*(?:projects?|personal\s+projects?|key\s+projects?|academic\s+projects?)\s*:?\s*$", re.I),
    "certifications": re.compile(r"^\s*(?:certifications?|certificates?|licenses?)\s*:?\s*$", re.I),
    "skills": re.compile(r"^\s*(?:technical\s+)?skills(?:\s+&\s+tools)?\s*:?\s*$", re.I),
}


def _split_sections(text: str) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {k: [] for k in SECTION_HEADERS}
    current: str | None = None
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        matched_header = None
        for sec_name, pat in SECTION_HEADERS.items():
            if pat.match(line):
                matched_header = sec_name
                break
        if matched_header:
            current = matched_header
            continue
        if current:
            sections[current].append(line)
    return sections


def _extract_name(lines: list[str]) -> tuple[str | None, str]:
    for line in lines[:5]:
        cleaned = line.strip(" |-•")
        if not cleaned or len(cleaned) > 60:
            continue
        if "@" in cleaned or re.search(r"\d", cleaned) or re.search(r"http|linkedin|github|resume|curriculum", cleaned, re.I):
            continue
        words = cleaned.split()
        if 2 <= len(words) <= 4 and all(re.match(r"^[A-Za-z.'\-]+$", w) for w in words):
            return cleaned, "medium"
    return None, "missing"


def _extract_phone(text: str) -> tuple[str | None, str]:
    for match in PHONE_RE.findall(text[:1200]):
        digits = re.sub(r"\D", "", match)
        if 10 <= len(digits) <= 13:
            return match.strip(), "high"
    return None, "missing"


def _extract_location(lines: list[str]) -> tuple[str | None, str]:
    header_text = "\n".join(lines[:6])
    loc_match = re.search(
        r"\b([A-Z][a-zA-Z.\s]{1,25},\s*(?:[A-Z]{2}|India|USA|United States|UK|Canada|Germany|Singapore|Remote))\b",
        header_text,
    )
    if loc_match:
        return loc_match.group(1).strip(), "medium"
    if re.search(r"\bremote\b", header_text, re.I):
        return "Remote", "low"
    return None, "missing"


def _suggest_roles(technical_skills: list[str], text: str) -> dict[str, list[str]]:
    """Suggest roles purely as labeled suggestions derived from evidenced skills."""
    lowered_skills = {s.lower() for s in technical_skills}
    lowered_text = text.lower()
    roles: list[str] = []
    categories: list[str] = []
    role_types: list[str] = []

    has_fe = bool(lowered_skills & {"react", "vue.js", "angular", "next.js", "html", "css", "tailwind css", "typescript", "javascript"})
    has_be = bool(lowered_skills & {"python", "fastapi", "django", "flask", "node.js", "java", "go", "postgresql", "mongodb", "sql"})
    has_data = bool(lowered_skills & {"machine learning", "deep learning", "nlp", "llms", "pytorch", "tensorflow", "pandas", "numpy", "data analysis"})
    has_devops = bool(lowered_skills & {"docker", "kubernetes", "aws", "azure", "gcp", "terraform", "ci/cd"})

    if has_fe and has_be:
        roles.append("Full-Stack Developer")
        categories.append("engineering")
        role_types.append("Full-Stack")
    if has_fe:
        roles.append("Frontend Developer")
        if "engineering" not in categories:
            categories.append("engineering")
        role_types.append("Frontend")
    if has_be:
        roles.append("Backend Developer")
        if "engineering" not in categories:
            categories.append("engineering")
        role_types.append("Backend")
    if has_data:
        roles.append("Data / AI Engineer")
        categories.append("data_ai")
        role_types.append("Data & AI")
    if has_devops:
        roles.append("DevOps / Cloud Engineer")
        if "engineering" not in categories:
            categories.append("engineering")
        role_types.append("Infrastructure")
    if not roles and re.search(r"\b(ui/ux|figma|design)\b", lowered_text):
        roles.append("UI/UX Designer")
        categories.append("product_design")
        role_types.append("Design")

    return {
        "preferred_roles": roles[:4],
        "job_categories": categories[:3],
        "role_types": role_types[:4],
    }


def extract_profile_from_resume(
    extracted_text: str,
    account_email: str = "",
) -> dict[str, Any]:
    """
    Parse resume text into structured, evidence-backed profile fields, confidence levels,
    needs_review flags, and clearly separated AI/keyword role suggestions.
    """
    lines = [l.strip() for l in (extracted_text or "").splitlines() if l.strip()]
    sections = _split_sections(extracted_text or "")

    full_name, name_conf = _extract_name(lines)
    phone, phone_conf = _extract_phone(extracted_text or "")
    location, loc_conf = _extract_location(lines)

    email_match = EMAIL_RE.search((extracted_text or "")[:1500])
    resume_email = email_match.group(0).strip() if email_match else None
    email_mismatch = bool(
        resume_email and account_email and resume_email.lower() != account_email.strip().lower()
    )

    # Skills split into technical vs soft
    all_skills = extract_skills_from_text(extracted_text or "")
    technical_skills = [s for s in all_skills if s.lower() not in SOFT_SKILLS]
    soft_skills = [s for s in all_skills if s.lower() in SOFT_SKILLS]

    # Education (only when evidenced)
    edu_text = "\n".join(sections["education"]) if sections["education"] else (extracted_text or "")
    education_level: str | None = None
    degree: str | None = None
    university: str | None = None
    graduation_year: int | None = None

    for pattern, level in DEGREE_PATTERNS:
        m = re.search(pattern, edu_text, re.I)
        if m:
            education_level = level
            degree = m.group(0).strip()
            break

    if sections["education"]:
        for line in sections["education"]:
            if re.search(r"\b(university|college|institute|school\s+of|academy)\b", line, re.I):
                university = line[:120]
                break
        yr_match = GRAD_YEAR_RE.search("\n".join(sections["education"]))
        if yr_match:
            graduation_year = int(yr_match.group(1))

    # Experience duration (ONLY when explicitly stated — never guessed!)
    exp_match = EXP_YEARS_RE.search(extracted_text or "")
    experience_years: float | None = float(exp_match.group(1)) if exp_match else None

    work_experience = sections["experience"][:8]
    internships = sections["internships"][:6]
    projects = sections["projects"][:6]
    certifications = sections["certifications"][:6]

    experience_description = "\n".join(work_experience + internships)[:1200] if (work_experience or internships) else ""

    field_confidence = {
        "full_name": name_conf,
        "phone": phone_conf,
        "email": "high" if resume_email else "missing",
        "location": loc_conf,
        "education": "medium" if education_level else "missing",
        "degree": "medium" if degree else "missing",
        "university": "medium" if university else "missing",
        "graduation_year": "medium" if graduation_year else "missing",
        "technical_skills": "high" if technical_skills else "missing",
        "experience_years": "high" if experience_years is not None else "missing",
    }

    needs_review: list[str] = []
    if not full_name:
        needs_review.append("full_name")
    if not phone:
        needs_review.append("phone")
    if email_mismatch:
        needs_review.append("email")
    if not technical_skills:
        needs_review.append("technical_skills")
    if experience_years is None:
        needs_review.append("experience_years")
    if not education_level:
        needs_review.append("education")

    return {
        "extracted": {
            "full_name": full_name,
            "phone": phone,
            "email": resume_email,
            "account_email": account_email,
            "email_mismatch": email_mismatch,
            "location": location,
            "education": education_level,
            "degree": degree,
            "university": university,
            "graduation_year": graduation_year,
            "technical_skills": technical_skills,
            "soft_skills": soft_skills,
            "work_experience": work_experience,
            "internships": internships,
            "projects": projects,
            "certifications": certifications,
            "experience_years": experience_years,
            "experience_description": experience_description,
        },
        "suggestions": _suggest_roles(technical_skills, extracted_text or ""),
        "field_confidence": field_confidence,
        "needs_review": needs_review,
    }
