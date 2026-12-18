"""Public Greenhouse job board adapter."""

from __future__ import annotations

import logging
import re
from typing import Any

import httpx

from app.config import get_settings
from app.services.sources.base import (
    extract_requirements_lines,
    infer_employment_type,
    parse_iso_datetime,
    prioritize_and_limit_jobs,
    strip_html,
)
from app.utils.method_detector import detect_application_method
from app.utils.security import utc_now

logger = logging.getLogger(__name__)

GREENHOUSE_API_TEMPLATE = "https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true"


def normalize_greenhouse_job(board: str, raw_job: dict[str, Any]) -> dict[str, Any]:
    title = str(raw_job.get("title") or "Untitled Role").strip()
    location_obj = raw_job.get("location") or {}
    location = (
        str(location_obj.get("name")).strip()
        if isinstance(location_obj, dict) and location_obj.get("name")
        else "Remote / Unspecified"
    )
    description = strip_html(str(raw_job.get("content") or ""))
    company_name = board.replace("-", " ").replace("_", " ").title()
    external_id = str(raw_job.get("id") or "").strip()

    meta_hint = ""
    metadata = raw_job.get("metadata")
    if isinstance(metadata, list):
        for entry in metadata:
            if isinstance(entry, dict) and "employment" in str(entry.get("name", "")).lower():
                meta_hint = str(entry.get("value") or "")
                break

    job_url = str(raw_job.get("absolute_url") or "")
    detected = detect_application_method(description=description, job_url=job_url, is_demo=False)
    return {
        "external_job_id": f"{board}:{external_id}",
        "title": title,
        "company": company_name,
        "location": location,
        "description": description or f"See original posting on Greenhouse for {title}.",
        "requirements": extract_requirements_lines(description),
        "employment_type": infer_employment_type(title, description, meta_hint),
        "source": "greenhouse",
        "ats_type": "greenhouse",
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
        "posted_at": parse_iso_datetime(raw_job.get("updated_at") or raw_job.get("first_published"))
        or utc_now(),
    }


def fetch_greenhouse_board(
    board: str,
    timeout_seconds: float = 10.0,
) -> tuple[list[dict[str, Any]], str | None]:
    """Fetch public Greenhouse job postings. Never raises on network failure."""
    safe_board = re.sub(r"[^a-zA-Z0-9_\-]", "", board.strip())
    if not safe_board:
        return [], f"Invalid Greenhouse board identifier: {board!r}"

    url = GREENHOUSE_API_TEMPLATE.format(board=safe_board)
    try:
        with httpx.Client(timeout=timeout_seconds, follow_redirects=True) as client:
            response = client.get(url)
            response.raise_for_status()
            payload = response.json()
    except httpx.HTTPError as exc:
        logger.warning("Greenhouse fetch failed for '%s': %s", safe_board, exc)
        return [], f"Greenhouse board '{safe_board}' unavailable ({exc.__class__.__name__})"
    except ValueError:
        return [], f"Greenhouse board '{safe_board}' returned invalid JSON"

    raw_jobs = payload.get("jobs") if isinstance(payload, dict) else None
    if not isinstance(raw_jobs, list):
        return [], f"Greenhouse board '{safe_board}' returned unexpected structure"

    max_items = get_settings().max_jobs_per_source
    selected_items, _skipped = prioritize_and_limit_jobs(raw_jobs, title_key="title", max_items=max_items)
    normalized = [normalize_greenhouse_job(safe_board, item) for item in selected_items]
    return normalized, None
