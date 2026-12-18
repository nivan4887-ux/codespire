"""Optional Google Gemini AI integration with strict anti-hallucination fallbacks.

This module never makes external calls at import or startup time. Every public function
degrades cleanly to deterministic / template-based output when GEMINI_API_KEY is missing
or the Gemini API encounters an error.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from app.config import get_settings

logger = logging.getLogger(__name__)


def _extract_json_block(raw_text: str) -> dict[str, Any] | None:
    """Safely parse JSON from model text, tolerating markdown code fences."""
    if not raw_text:
        return None
    text = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.DOTALL)
    if fence_match:
        text = fence_match.group(1).strip()
    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end > start:
            try:
                parsed = json.loads(text[start : end + 1])
                return parsed if isinstance(parsed, dict) else None
            except json.JSONDecodeError:
                return None
        return None


def _call_gemini(prompt: str) -> str | None:
    """Invoke Gemini API using google-genai SDK if configured; return None on unavailability."""
    settings = get_settings()
    if not settings.gemini_enabled:
        return None

    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=settings.gemini_api_key)
        response = client.models.generate_content(
            model=settings.gemini_model,
            contents=prompt,
            config=types.GenerateContentConfig(
                temperature=0.2,
                response_mime_type="application/json",
            ),
        )
        return (response.text or "").strip() or None
    except Exception as exc:
        logger.warning("Gemini API call failed; using fallback logic. Error: %s", exc.__class__.__name__)
        return None


def extract_skills_with_ai(resume_text: str, baseline_skills: list[str]) -> tuple[list[str], str]:
    """Optionally enhance keyword-extracted skills using Gemini."""
    settings = get_settings()
    if not settings.gemini_enabled or not resume_text.strip():
        return baseline_skills, "keyword"

    prompt = f"""Extract ONLY skills that are explicitly stated in the resume text below.
Do NOT invent or assume skills.
Return strict JSON with this schema:
{{"skills": ["Skill 1", "Skill 2"]}}

Already detected skills: {json.dumps(baseline_skills)}

Resume text (truncated):
{resume_text[:6000]}
"""
    raw = _call_gemini(prompt)
    parsed = _extract_json_block(raw or "")
    if not parsed or not isinstance(parsed.get("skills"), list):
        return baseline_skills, "keyword"

    seen = {s.lower() for s in baseline_skills}
    merged = list(baseline_skills)
    for item in parsed["skills"]:
        skill = str(item).strip()
        if skill and len(skill) <= 50 and skill.lower() not in seen:
            seen.add(skill.lower())
            merged.append(skill)
    return merged, "gemini+keyword"


def enhance_match_with_ai(
    profile: dict[str, Any] | None,
    resume_skills: list[str],
    job: dict[str, Any],
    deterministic_result: dict[str, Any],
) -> dict[str, Any]:
    """Enrich a deterministic match result with Gemini reasoning when available."""
    settings = get_settings()
    if not settings.gemini_enabled:
        return deterministic_result

    profile_summary = {
        "education": (profile or {}).get("education", ""),
        "degree": (profile or {}).get("degree", ""),
        "experience_years": (profile or {}).get("experience_years", 0),
        "profile_skills": (profile or {}).get("skills", []),
        "resume_skills": resume_skills,
        "preferred_roles": (profile or {}).get("preferred_roles", []),
        "preferred_locations": (profile or {}).get("preferred_locations", []),
    }
    job_summary = {
        "title": job.get("title", ""),
        "company": job.get("company", ""),
        "location": job.get("location", ""),
        "employment_type": job.get("employment_type", ""),
        "requirements": job.get("requirements", [])[:15],
        "description": str(job.get("description", ""))[:2500],
    }

    prompt = f"""You are a career-matching assistant. Review this deterministic job match assessment
and refine the explanation and eligibility warnings WITHOUT fabricating any candidate credentials.
Keep the match score within +/-10 points of the deterministic score ({deterministic_result['match_score']}).

Candidate summary:
{json.dumps(profile_summary)}

Job summary:
{json.dumps(job_summary)}

Deterministic baseline:
{json.dumps(deterministic_result)}

Return strict JSON:
{{
  "match_score": number (0 to 100),
  "explanation": "Concise 2-3 sentence honest explanation grounded strictly in candidate data.",
  "experience_compatibility": "Short summary string",
  "eligibility_warnings": ["string", ...]
}}
"""
    raw = _call_gemini(prompt)
    parsed = _extract_json_block(raw or "")
    if not parsed:
        return deterministic_result

    result = dict(deterministic_result)
    base_score = float(deterministic_result["match_score"])
    try:
        ai_score = float(parsed.get("match_score", base_score))
        # Clamp within +/-10 of deterministic score so scoring stays stable and non-random.
        clamped = max(base_score - 10.0, min(base_score + 10.0, ai_score))
        result["match_score"] = round(max(0.0, min(100.0, clamped)), 1)
    except (TypeError, ValueError):
        pass

    explanation = str(parsed.get("explanation") or "").strip()
    if explanation:
        result["explanation"] = explanation

    exp_compat = str(parsed.get("experience_compatibility") or "").strip()
    if exp_compat:
        result["experience_compatibility"] = exp_compat

    ai_warnings = parsed.get("eligibility_warnings")
    if isinstance(ai_warnings, list):
        existing_warnings = list(deterministic_result.get("eligibility_warnings") or [])
        seen = {w.lower() for w in existing_warnings}
        for w in ai_warnings:
            text = str(w).strip()
            if text and text.lower() not in seen:
                seen.add(text.lower())
                existing_warnings.append(text)
        result["eligibility_warnings"] = existing_warnings

    result["matching_mode"] = "gemini+deterministic"
    return result


def generate_application_materials(
    user_name: str,
    profile: dict[str, Any] | None,
    resume_text: str,
    resume_skills: list[str],
    job: dict[str, Any],
    match_data: dict[str, Any],
) -> tuple[str, str, str]:
    """
    Generate tailored resume content and cover letter grounded ONLY in real user data.
    Returns (tailored_resume, cover_letter, generation_mode).
    """
    settings = get_settings()
    if settings.gemini_enabled:
        prompt = f"""You are an ethical career application assistant.
Draft a tailored resume summary/highlights document AND a concise cover letter for the candidate below.

STRICT TRUTHFULNESS RULES:
- Use ONLY facts explicitly present in the candidate profile and resume text.
- NEVER invent degrees, companies, job titles, dates, metrics, certifications, or achievements.
- Highlight relevant EXISTING skills that match the role.
- Return strict JSON with keys: "tailored_resume" and "cover_letter" (plain text / markdown strings).

Candidate Name: {user_name}
Profile: {json.dumps(profile or {}, default=str)}
Resume Skills: {json.dumps(resume_skills)}
Resume Text:
{resume_text[:6000]}

Target Job:
Title: {job.get('title', '')}
Company: {job.get('company', '')}
Location: {job.get('location', '')}
Employment Type: {job.get('employment_type', '')}
Requirements: {json.dumps(job.get('requirements', [])[:15])}
Description: {str(job.get('description', ''))[:2500]}

Matched Skills: {json.dumps(match_data.get('matched_skills', []))}
Missing Skills (do NOT claim the candidate has these): {json.dumps(match_data.get('missing_skills', []))}
"""
        raw = _call_gemini(prompt)
        parsed = _extract_json_block(raw or "")
        if parsed:
            tailored = str(parsed.get("tailored_resume") or "").strip()
            cover = str(parsed.get("cover_letter") or "").strip()
            if tailored and cover:
                return tailored, cover, "gemini"

    tailored, cover = _build_template_materials(
        user_name=user_name,
        profile=profile,
        resume_text=resume_text,
        resume_skills=resume_skills,
        job=job,
        match_data=match_data,
    )
    return tailored, cover, "template"


def _build_template_materials(
    user_name: str,
    profile: dict[str, Any] | None,
    resume_text: str,
    resume_skills: list[str],
    job: dict[str, Any],
    match_data: dict[str, Any],
) -> tuple[str, str]:
    """Deterministic, zero-hallucination template fallback for tailored resume and cover letter."""
    p = profile or {}
    full_name = p.get("full_name") or user_name or "Candidate"
    job_title = job.get("title", "the role")
    company = job.get("company", "your team")
    location = job.get("location", "Remote")

    all_skills: list[str] = []
    seen: set[str] = set()
    for skill in list(p.get("skills") or []) + list(resume_skills or []):
        s = str(skill).strip()
        if s and s.lower() not in seen:
            seen.add(s.lower())
            all_skills.append(s)

    matched = list(match_data.get("matched_skills") or [])
    missing = list(match_data.get("missing_skills") or [])

    degree_parts = [part for part in [p.get("degree"), p.get("university")] if part]
    if p.get("graduation_year"):
        degree_parts.append(f"Class of {p['graduation_year']}")
    education_line = ", ".join(degree_parts) or p.get("education") or "Not specified in profile"

    exp_years = p.get("experience_years")
    exp_header = f"{exp_years:g} year(s)" if exp_years is not None else "Not specified"
    exp_desc = str(p.get("experience_description") or "").strip()

    resume_lines = [
        f"# {full_name}",
        f"Target Role: {job_title} at {company} ({location})",
        "",
        "## Summary",
        (
            f"Candidate with {exp_header} of stated experience applying for the {job_title} "
            f"opportunity at {company}."
        ),
        "",
        "## Relevant Matched Skills (Verified from Profile & Resume)",
        ", ".join(matched) if matched else "Review your profile and resume skills to highlight direct overlaps.",
        "",
        "## All Listed Skills",
        ", ".join(all_skills) if all_skills else "No skills listed yet.",
        "",
        "## Experience",
        exp_desc if exp_desc else "See original resume excerpt below.",
        "",
        "## Education",
        education_line,
    ]
    if resume_text.strip():
        excerpt = resume_text.strip()[:2000]
        resume_lines.extend(["", "## Original Resume Excerpt", excerpt])

    if missing:
        resume_lines.extend(
            [
                "",
                "## Review Note (Not Claimed Above)",
                f"Job mentions additional skills not listed in your profile/resume: {', '.join(missing[:8])}.",
            ]
        )

    cover_lines = [
        f"Dear Hiring Team at {company},",
        "",
        f"I am writing to express my interest in the {job_title} position ({location}).",
    ]
    if matched:
        cover_lines.append(
            f"My existing background includes hands-on skills listed in my profile and resume that align with your requirements, including {', '.join(matched[:6])}."
        )
    if exp_desc:
        cover_lines.append(f"In my experience: {exp_desc[:600]}")
    elif exp_years:
        cover_lines.append(f"I bring {exp_years:g} year(s) of experience as stated in my profile.")

    if degree_parts or p.get("education"):
        cover_lines.append(f"Education: {education_line}.")

    cover_lines.extend(
        [
            "",
            f"I would welcome the opportunity to discuss how my existing skills and background can contribute to the {job_title} role at {company}.",
            "",
            "Sincerely,",
            full_name,
            "",
            "[Draft generated by ApplyFlow template fallback using only your provided profile and resume. Please review before submitting.]",
        ]
    )

    return "\n".join(resume_lines), "\n".join(cover_lines)
