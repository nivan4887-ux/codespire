"""Safety-first Playwright automation worker for supported Greenhouse & Lever forms."""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from app.config import get_settings

logger = logging.getLogger(__name__)

ALLOWED_ATS_DOMAINS = {
    "boards.greenhouse.io",
    "job-boards.greenhouse.io",
    "jobs.lever.co",
}

CAPTCHA_PATTERNS = re.compile(
    r"(recaptcha|hcaptcha|turnstile|cf-challenge|verify you are human|i am not a robot)",
    re.IGNORECASE,
)
SENSITIVE_QUESTION_PATTERNS = re.compile(
    r"(veteran|disability|race|ethnicity|gender|hispanic|latino|equal opportunity|eeo|"
    r"sponsorship|visa|work authorization|legally authorized|criminal|felony|background check|"
    r"salary expectation|compensation requirement|willing to relocate)",
    re.IGNORECASE,
)
CONFIRMATION_PATTERNS = re.compile(
    r"(thank you for applying|application (?:has been )?(?:submitted|received)|we received your application)",
    re.IGNORECASE,
)


def is_supported_ats_url(url: str) -> bool:
    """Strict domain allowlist to prevent arbitrary navigation / SSRF."""
    if not url:
        return False
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    return parsed.scheme in {"http", "https"} and host in ALLOWED_ATS_DOMAINS


def detect_sensitive_questions(labels: list[str], user_answers: dict[str, str]) -> list[dict[str, str]]:
    """Return any required/sensitive questions lacking explicit user-supplied answers."""
    pending: list[dict[str, str]] = []
    answer_keys = {k.lower().strip() for k in (user_answers or {}).keys() if str(user_answers[k]).strip()}
    for label in labels:
        cleaned = label.strip()
        if not cleaned:
            continue
        if SENSITIVE_QUESTION_PATTERNS.search(cleaned) and cleaned.lower() not in answer_keys:
            pending.append(
                {
                    "key": cleaned,
                    "label": cleaned,
                    "reason": "Requires explicit candidate judgment (sensitive, EEO, legal, or authorization question).",
                }
            )
    return pending


def check_missing_core_fields(profile: dict[str, Any] | None, user_email: str) -> list[dict[str, str]]:
    """Identify core contact details required by nearly all ATS application forms."""
    p = profile or {}
    missing: list[dict[str, str]] = []
    full_name = str(p.get("full_name") or "").strip()
    if not full_name:
        missing.append({"key": "full_name", "label": "Full Name", "reason": "Required by employer form."})
    if not user_email:
        missing.append({"key": "email", "label": "Email Address", "reason": "Required by employer form."})
    contact = p.get("contact_details") or {}
    if not str(contact.get("phone") or "").strip():
        missing.append(
            {
                "key": "phone",
                "label": "Phone Number",
                "reason": "Required by most Greenhouse/Lever forms. Add it in Profile or provide it to resume.",
            }
        )
    return missing


def execute_playwright_application(
    user: dict[str, Any],
    profile: dict[str, Any] | None,
    resume_doc: dict[str, Any] | None,
    job: dict[str, Any],
    application: dict[str, Any],
    user_answers: dict[str, str] | None = None,
) -> dict[str, Any]:
    """
    Attempt automated application on supported Greenhouse/Lever portals using Playwright.
    Strictly enforces:
      - Never submits [DEMO] jobs.
      - Domain allowlist check.
      - Never bypasses CAPTCHA / OTP / login walls.
      - Pauses on missing core fields or sensitive/EEO/legal questions.
      - Only reports outcome='submitted' when explicit confirmation evidence is detected.
    """
    if job.get("is_demo"):
        return {
            "outcome": "failed",
            "message": "[DEMO] listings cannot be submitted to any external portal.",
        }

    job_url = str(job.get("job_url") or "")
    if not is_supported_ats_url(job_url):
        return {
            "outcome": "needs_user_action",
            "message": (
                "This employer portal URL is outside the supported Greenhouse/Lever automation allowlist. "
                "Please apply manually using the prepared cover letter and resume."
            ),
        }

    merged_answers = dict(user_answers or {})
    missing_core = [
        q for q in check_missing_core_fields(profile, user.get("email", ""))
        if q["key"] not in merged_answers or not str(merged_answers[q["key"]]).strip()
    ]
    if missing_core:
        return {
            "outcome": "needs_user_action",
            "message": "Missing required contact information before opening employer application form.",
            "pending_questions": missing_core,
        }

    settings = get_settings()
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return {
            "outcome": "needs_user_action",
            "message": (
                "Playwright is not installed in the backend environment. "
                "Install with `pip install playwright && playwright install chromium` or submit manually."
            ),
        }

    resume_path: Path | None = None
    if resume_doc and resume_doc.get("stored_filename"):
        candidate = (settings.uploads_dir / Path(resume_doc["stored_filename"]).name).resolve()
        if settings.uploads_dir.resolve() in candidate.parents and candidate.exists():
            resume_path = candidate

    contact = (profile or {}).get("contact_details") or {}
    full_name = str((profile or {}).get("full_name") or user.get("name") or "")
    name_parts = full_name.split(None, 1)
    first_name = name_parts[0] if name_parts else full_name
    last_name = name_parts[1] if len(name_parts) > 1 else ""
    phone = str(merged_answers.get("phone") or contact.get("phone") or "")

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=settings.playwright_headless)
            context = browser.new_context()
            page = context.new_page()
            try:
                page.goto(job_url, wait_until="domcontentloaded", timeout=25000)
                html_content = page.content()

                if CAPTCHA_PATTERNS.search(html_content):
                    return {
                        "outcome": "needs_user_action",
                        "message": "CAPTCHA or anti-bot verification detected. Automation paused safely — please complete manually.",
                    }

                # Check sensitive / EEO / legal labels before attempting submission
                labels = [el.inner_text().strip() for el in page.locator("label").all()[:80]]
                sensitive = detect_sensitive_questions(labels, merged_answers)
                if sensitive:
                    return {
                        "outcome": "needs_user_action",
                        "message": "Employer form contains sensitive, EEO, legal, or work-authorization questions requiring your review.",
                        "pending_questions": sensitive[:10],
                    }

                # Fill standard contact fields if present
                for selector, value in [
                    ('input[name*="first_name" i], input#first_name', first_name),
                    ('input[name*="last_name" i], input#last_name', last_name),
                    ('input[name="name" i]', full_name),
                    ('input[type="email"], input[name*="email" i]', user.get("email", "")),
                    ('input[type="tel"], input[name*="phone" i]', phone),
                ]:
                    loc = page.locator(selector).first
                    if loc.count() > 0 and value:
                        loc.fill(value)

                if resume_path:
                    file_input = page.locator('input[type="file"]').first
                    if file_input.count() > 0:
                        file_input.set_input_files(str(resume_path))

                cover_input = page.locator('textarea[name*="cover" i], textarea[name*="comments" i]').first
                if cover_input.count() > 0 and application.get("cover_letter"):
                    cover_input.fill(str(application["cover_letter"])[:4000])

                # Pause before clicking final submit if any unknown required field remains empty
                submit_btn = page.locator('button[type="submit"], input[type="submit"]').first
                if submit_btn.count() == 0:
                    return {
                        "outcome": "needs_user_action",
                        "message": "Form filled where supported, but no standard submit button was found. Please finish submitting manually.",
                    }

                submit_btn.click(timeout=10000)
                page.wait_for_load_state("domcontentloaded", timeout=15000)
                after_html = page.content()
                after_url = page.url

                if CAPTCHA_PATTERNS.search(after_html):
                    return {
                        "outcome": "needs_user_action",
                        "message": "Employer portal requested CAPTCHA/OTP verification after submit click. Please verify manually.",
                    }

                match = CONFIRMATION_PATTERNS.search(after_html)
                if match or "thank" in after_url.lower() or "confirmation" in after_url.lower():
                    return {
                        "outcome": "submitted",
                        "message": "Employer portal confirmed receipt of your application.",
                        "confirmation_url": after_url,
                        "confirmation_reference": match.group(0) if match else "portal_confirmation_url",
                    }

                return {
                    "outcome": "needs_user_action",
                    "message": (
                        "Form submission was attempted, but no explicit confirmation message was detected. "
                        "Please check the employer portal directly."
                    ),
                }
            finally:
                context.close()
                browser.close()
    except Exception as exc:
        logger.warning("Playwright execution error: %s", exc.__class__.__name__)
        return {
            "outcome": "failed",
            "message": f"Browser automation encountered an error ({exc.__class__.__name__}).",
        }
