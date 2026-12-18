"""Intelligent employer application method classification and instruction extraction.

Classifications:
- DIRECT_FORM:     Supported ATS application form (Greenhouse, Lever).
- GOOGLE_FORM:     Explicit Google Form link (docs.google.com/forms or forms.gle).
- EMAIL:           Employer explicitly requests application/resume by verified email.
- FORM_THEN_EMAIL: Employer explicitly requires BOTH a form AND emailing documents after.
- MANUAL:          Custom/external careers portal or instructions requiring manual steps.
- UNKNOWN:         Insufficient information to determine how to apply.
"""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlparse

EMAIL_PATTERN = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")
GOOGLE_FORM_PATTERN = re.compile(
    r"https?://(?:docs\.google\.com/forms/[^\s\"'<>)]+|forms\.gle/[A-Za-z0-9_\-]+)",
    re.IGNORECASE,
)

# Reject obvious placeholder, dummy, legal, or automated addresses.
PLACEHOLDER_DOMAINS = {
    "example.com", "example.org", "example.net", "company.com", "yourdomain.com",
    "domain.com", "email.com", "test.com", "placeholder.com", "acme.com",
}
PLACEHOLDER_LOCAL_PREFIXES = {
    "noreply", "no-reply", "donotreply", "do-not-reply", "privacy", "legal",
    "dpo", "security", "abuse", "support", "help", "info", "press", "media",
    "accessibility", "accommodations",
}

SUPPORTED_ATS_HOSTS = {
    "boards.greenhouse.io",
    "job-boards.greenhouse.io",
    "jobs.lever.co",
}

EMAIL_APPLY_INTENT = re.compile(
    r"(?:apply\s+(?:via|by)\s+email|"
    r"apply\s+(?:at|to)\s+[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}|"
    r"send\s+(?:your\s+)?(?:resume|cv|application|portfolio)(?:\s+and\s+\w+)?\s+to|"
    r"email\s+(?:your\s+)?(?:resume|cv|application|documents)(?:\s+and\s+\w+)?\s+to|"
    r"submit\s+(?:your\s+)?(?:resume|cv|application)\s+(?:via|by|to)\s+email)",
    re.IGNORECASE,
)

FORM_THEN_EMAIL_INTENT = re.compile(
    r"(?:(?:after|once)\s+(?:submitting|completing|filling)\s+(?:the|this|our)?\s*form|"
    r"complete\s+(?:the|this|our)?\s*form(?:\s+at\s+\S+)?\s+(?:and\s+then|then|followed\s+by)|"
    r"fill\s+(?:out\s+)?(?:the|this|our)?\s*form(?:\s+at\s+\S+)?\s+(?:and\s+then|then|and\s+(?:also\s+)?email))",
    re.IGNORECASE,
)

MANUAL_INSTRUCTION_INTENT = re.compile(
    r"(?:apply\s+in\s+person|walk-in|contact\s+our\s+office|visit\s+our\s+careers\s+page|"
    r"referral\s+only|internal\s+portal|create\s+an\s+account\s+on\s+workday)",
    re.IGNORECASE,
)


def extract_verified_email(text: str) -> str | None:
    """
    Extract a verified recipient email ONLY when text expresses explicit application intent.
    Filters out placeholders such as hiring@company.com, noreply@..., privacy@..., example.com.
    """
    if not text or not EMAIL_APPLY_INTENT.search(text):
        return None
    for candidate in EMAIL_PATTERN.findall(text):
        email = candidate.strip().rstrip(".,;:")
        local, _, domain = email.lower().partition("@")
        if not domain or domain in PLACEHOLDER_DOMAINS:
            continue
        if local in PLACEHOLDER_LOCAL_PREFIXES:
            continue
        if local == "hiring" and domain in {"company.com", "yourcompany.com", "example.com"}:
            continue
        return email
    return None


def extract_instruction_snippet(text: str) -> str:
    """Extract the most relevant sentence(s) describing how to apply."""
    if not text:
        return ""
    lines = [line.strip() for line in re.split(r"[\n\r]+|(?<=[.!?])\s+", text) if line.strip()]
    matched = [
        line
        for line in lines
        if re.search(
            r"(apply|send\s+(?:your\s+)?resume|email\s+(?:your\s+)?|google\s+form|docs\.google\.com/forms|forms\.gle|complete\s+the\s+form)",
            line,
            re.IGNORECASE,
        )
    ]
    return " ".join(matched[:2])[:400]


def detect_application_method(
    description: str,
    job_url: str = "",
    instructions: str = "",
    is_demo: bool = False,
) -> dict[str, Any]:
    """
    Inspect job description, explicit instructions, and application URL to classify
    the employer's required application method accurately.
    """
    if is_demo:
        return {
            "application_method": "MANUAL",
            "application_instructions": "Demo listing only — automated submission disabled.",
            "verified_recipient_email": None,
            "form_url": None,
            "requires_form": False,
            "requires_email": False,
            "is_supported_automation": False,
            "application_channel": "demo",
            "application_email": None,
        }

    combined = "\n".join(part for part in [instructions, description] if part).strip()
    snippet = extract_instruction_snippet(combined)

    google_form_match = GOOGLE_FORM_PATTERN.search(f"{job_url}\n{combined}")
    google_form_url = google_form_match.group(0).rstrip(".,;)") if google_form_match else None

    verified_email = extract_verified_email(combined)
    parsed_host = (urlparse(job_url).hostname or "").lower() if job_url else ""
    is_supported_ats = parsed_host in SUPPORTED_ATS_HOSTS

    has_form_then_email = bool(FORM_THEN_EMAIL_INTENT.search(combined))

    # 1. Hybrid: FORM_THEN_EMAIL (requires BOTH form AND verified email)
    if (google_form_url or is_supported_ats) and verified_email and has_form_then_email:
        form_url = google_form_url or job_url
        return {
            "application_method": "FORM_THEN_EMAIL",
            "application_instructions": snippet or "Complete the required form first, then email your resume.",
            "verified_recipient_email": verified_email,
            "form_url": form_url,
            "requires_form": True,
            "requires_email": True,
            "is_supported_automation": True,
            "application_channel": "form_then_email",
            "application_email": verified_email,
        }

    # 2. Google Form (explicit link in description or job_url)
    if google_form_url:
        return {
            "application_method": "GOOGLE_FORM",
            "application_instructions": snippet or "Submit your application via the provided Google Form.",
            "verified_recipient_email": verified_email,
            "form_url": google_form_url,
            "requires_form": True,
            "requires_email": False,
            "is_supported_automation": True,
            "application_channel": "google_form",
            "application_email": None,
        }

    # 3. Email-only application (explicit email intent + verified non-placeholder email)
    if verified_email:
        return {
            "application_method": "EMAIL",
            "application_instructions": snippet or f"Send your application and resume to {verified_email}.",
            "verified_recipient_email": verified_email,
            "form_url": None,
            "requires_form": False,
            "requires_email": True,
            "is_supported_automation": True,
            "application_channel": "email",
            "application_email": verified_email,
        }

    # 4. Direct supported ATS form (Greenhouse / Lever)
    if is_supported_ats:
        return {
            "application_method": "DIRECT_FORM",
            "application_instructions": snippet or "Apply directly through the employer's ATS application form.",
            "verified_recipient_email": None,
            "form_url": job_url,
            "requires_form": True,
            "requires_email": False,
            "is_supported_automation": True,
            "application_channel": "ats_form",
            "application_email": None,
        }

    # 5. Manual application (external portal URL or explicit manual instructions)
    if job_url or MANUAL_INSTRUCTION_INTENT.search(combined) or EMAIL_APPLY_INTENT.search(combined):
        reason = (
            "Employer requested email submission, but no verified non-placeholder recipient email was found."
            if EMAIL_APPLY_INTENT.search(combined) and not verified_email
            else (snippet or "Apply manually via the employer's official careers portal.")
        )
        return {
            "application_method": "MANUAL",
            "application_instructions": reason,
            "verified_recipient_email": None,
            "form_url": job_url or None,
            "requires_form": False,
            "requires_email": False,
            "is_supported_automation": False,
            "application_channel": "manual",
            "application_email": None,
        }

    # 6. Unknown (no URL, no instructions, no verified email)
    return {
        "application_method": "UNKNOWN",
        "application_instructions": "Application method could not be determined from this listing.",
        "verified_recipient_email": None,
        "form_url": None,
        "requires_form": False,
        "requires_email": False,
        "is_supported_automation": False,
        "application_channel": "manual",
        "application_email": None,
    }
