"""Public Lever job postings adapter."""

from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
from typing import Any

import httpx

from app.config import get_settings
from app.services.sources.base import (
    extract_requirements_lines,
    infer_employment_type,
    prioritize_and_limit_jobs,
    strip_html,
)
from app.utils.method_detector import detect_application_method
from app.utils.security import utc_now

logger = logging.getLogger(__name__)

LEVER_API_TEMPLATE = "https://api.lever.co/v0/postings/{company}?mode=json"


def _parse_lever_timestamp(raw_ms: Any) -> datetime | None:
    if raw_ms is None:
        return None
    try:
        return datetime.fromtimestamp(float(raw_ms) / 1000.0, tz=timezone.utc)
    except (TypeError, ValueError, OSError):
        return None


def normalize_lever_job(company_slug: str, raw_job: dict[str, Any]) -> dict[str, Any]:
    title = str(raw_job.get("text") or "Untitled Role").strip()
    categories = raw_job.get("categories") or {}
    location = str(categories.get("location") or "Remote / Unspecified").strip()
    commitment = str(categories.get("commitment") or "").strip()

    desc_plain = str(raw_job.get("descriptionPlain") or "").strip()
    if not desc_plain:
        desc_plain = strip_html(str(raw_job.get("description") or ""))

    list_items: list[str] = []
    for section in raw_job.get("lists") or []:
        if isinstance(section, dict):
            content_text = strip_html(str(section.get("content") or ""))
            for line in content_text.splitlines():
                cleaned = line.strip(" -•*\t")
                if 5 <= len(cleaned) <= 180:
                    list_items.append(cleaned)
    full_description = desc_plain
    if list_items and len(full_description) < 300:
        full_description = f"{desc_plain}\n\n" + "\n".join(f"- {item}" for item in list_items[:10])

    requirements = extract_requirements_lines(full_description)
    if not requirements and list_items:
        requirements = list_items[:12]

    company_name = company_slug.replace("-", " ").replace("_", " ").title()
    external_id = str(raw_job.get("id") or "").strip()
    job_url = str(raw_job.get("hostedUrl") or raw_job.get("applyUrl") or "").strip()
    detected = detect_application_method(description=full_description, job_url=job_url, is_demo=False)

    return {
        "external_job_id": f"{company_slug}:{external_id}",
        "title": title,
        "company": company_name,
        "location": location,
        "description": full_description or f"See original posting on Lever for {title}.",
        "requirements": requirements,
        "employment_type": infer_employment_type(title, full_description, commitment),
        "source": "lever",
        "ats_type": "lever",
        "application_method": detected["application_method"],
        "application_instructions": detected["application_instructions"],
        "verified_recipient_email": detected["verified_recipient_email"],
        "form_url": detected["form_url"],
        "requires_form": detected["requires_form"],
        "requires_email": detected["requires_email"],
        "application_channel": detected["application_channel"],
        "application_email": detected["application_email"],
        "job_url": job_url,
        "is_demo": False,
        "is_active": True,
        "posted_at": _parse_lever_timestamp(raw_job.get("createdAt")) or utc_now(),
    }


def fetch_lever_board(
    company_slug: str,
    timeout_seconds: float = 10.0,
) -> tuple[list[dict[str, Any]], str | None]:
    """Fetch public Lever postings JSON. Never raises on network failure."""
    safe_slug = re.sub(r"[^a-zA-Z0-9_\-]", "", company_slug.strip())
    if not safe_slug:
        return [], f"Invalid Lever company slug: {company_slug!r}"

    url = LEVER_API_TEMPLATE.format(company=safe_slug)
    max_items = get_settings().max_jobs_per_source
    collected: list[dict[str, Any]] = []
    page_size = 100
    skip = 0
    max_pages = 10

    try:
        with httpx.Client(timeout=timeout_seconds, follow_redirects=True) as client:
            for _ in range(max_pages):
                paged_url = f"{url}&limit={page_size}&skip={skip}"
                response = client.get(paged_url)
                response.raise_for_status()
                page = response.json()
                if not isinstance(page, list):
                    return [], f"Lever board '{safe_slug}' returned unexpected structure"
                if not page:
                    break
                collected.extend(page)
                if len(page) < page_size:
                    break
                skip += page_size
    except httpx.HTTPError as exc:
        logger.warning("Lever fetch failed for '%s': %s", safe_slug, exc)
        return [], f"Lever board '{safe_slug}' unavailable ({exc.__class__.__name__})"
    except ValueError:
        return [], f"Lever board '{safe_slug}' returned invalid JSON"

    selected_items, _skipped = prioritize_and_limit_jobs(collected, title_key="text", max_items=max_items)
    normalized = [normalize_lever_job(safe_slug, item) for item in selected_items]
    return normalized, None
