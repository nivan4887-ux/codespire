"""Shared helpers and normalization interface for job source adapters."""

from __future__ import annotations

import hashlib
import html
import re
from datetime import datetime
from typing import Any

from app.utils.file_parser import extract_skills_from_text

EMAIL_REGEX = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")

ENGINEERING_ROLE_PATTERN = re.compile(
    r"\b(software|engineer|developer|frontend|front-end|front end|backend|back-end|back end|"
    r"full[\s-]?stack|fullstack|web|react|typescript|javascript|python|node|mobile|ios|android|"
    r"devops|sre|platform|infrastructure|data engineer|machine learning|ml|ai engineer|qa|sdet)\b",
    re.IGNORECASE,
)


def is_engineering_role(title: str) -> bool:
    """Return True when a job title clearly belongs to engineering/technical roles."""
    return bool(ENGINEERING_ROLE_PATTERN.search(title or ""))


def prioritize_and_limit_jobs(
    raw_items: list[dict[str, Any]],
    title_key: str,
    max_items: int,
) -> tuple[list[dict[str, Any]], int]:
    """
    Sort engineering/technical postings ahead of non-engineering postings WITHOUT
    permanently excluding non-engineering roles. Avoids alphabetical truncation bugs.
    Returns (selected_items, skipped_count).
    """
    engineering: list[dict[str, Any]] = []
    other: list[dict[str, Any]] = []
    for item in raw_items:
        if not isinstance(item, dict) or item.get("id") is None or item.get("id") == "":
            continue
        if is_engineering_role(str(item.get(title_key) or "")):
            engineering.append(item)
        else:
            other.append(item)

    ordered = engineering + other
    if max_items <= 0 or len(ordered) <= max_items:
        return ordered, 0
    return ordered[:max_items], len(ordered) - max_items


def strip_html(raw_html: str) -> str:
    if not raw_html:
        return ""
    text = html.unescape(raw_html)
    text = re.sub(r"<(br|p|div|li|h[1-6])[^>]*>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def infer_employment_type(title: str, description: str, hint: str = "") -> str:
    combined = f"{title} {hint} {description[:600]}".lower()
    if "intern" in title.lower() or "internship" in combined:
        return "Internship"
    if "contract" in combined or "contractor" in combined:
        return "Contract"
    if "part-time" in combined or "part time" in combined:
        return "Part-time"
    return "Full-time"


def extract_requirements_lines(description: str) -> list[str]:
    lines: list[str] = []
    for raw_line in description.splitlines():
        line = raw_line.strip(" -•*\t")
        if 12 <= len(line) <= 180 and re.search(
            r"\b(experience|proficient|knowledge|familiar|degree|python|sql|react|api|docker|cloud|aws|years?)\b",
            line,
            flags=re.IGNORECASE,
        ):
            lines.append(line)
        if len(lines) >= 8:
            break

    skills = extract_skills_from_text(description)
    combined = list(skills[:10])
    seen = {item.lower() for item in combined}
    for line in lines:
        if line.lower() not in seen:
            seen.add(line.lower())
            combined.append(line)
    return combined[:15]


def extract_application_email(text: str) -> str | None:
    """Extract an application email address only when text explicitly mentions applying/sending."""
    if not text:
        return None
    if not re.search(r"\b(apply|send\s+(?:your\s+)?resume|email\s+(?:your\s+)?(?:cv|resume|application))\b", text, re.I):
        return None
    for match in EMAIL_REGEX.findall(text):
        lowered = match.lower()
        if any(skip in lowered for skip in ("example.com", "noreply", "no-reply", "privacy@", "legal@")):
            continue
        return match
    return None


def parse_iso_datetime(raw: str | None) -> datetime | None:
    if not raw:
        return None
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None


def compute_content_hash(job: dict[str, Any]) -> str:
    """Compute a deterministic hash of job content for meaningful-change detection."""
    reqs = "|".join(sorted(str(r).strip().lower() for r in (job.get("requirements") or [])))
    canonical = "||".join(
        [
            str(job.get("title") or "").strip().lower(),
            str(job.get("company") or "").strip().lower(),
            str(job.get("location") or "").strip().lower(),
            str(job.get("employment_type") or "").strip().lower(),
            str(job.get("description") or "").strip().lower()[:2000],
            reqs,
        ]
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def compute_dedup_fingerprint(job: dict[str, Any]) -> str:
    """Cross-source fingerprint using normalized company, title, and location."""
    raw = "|".join(
        [
            re.sub(r"[^a-z0-9]+", "", str(job.get("company") or "").lower()),
            re.sub(r"[^a-z0-9]+", "", str(job.get("title") or "").lower()),
            re.sub(r"[^a-z0-9]+", "", str(job.get("location") or "").lower()),
        ]
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()
