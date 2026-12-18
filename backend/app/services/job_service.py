"""Job discovery service with Greenhouse + Lever adapters, change detection, and demo fallback."""

from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
from typing import Any

import httpx
from fastapi import HTTPException, status
from pymongo import DESCENDING
from pymongo.database import Database

from app.config import get_settings
from app.services.sources.base import (
    compute_content_hash,
    compute_dedup_fingerprint,
    prioritize_and_limit_jobs,
)
from app.services.sources.greenhouse import GREENHOUSE_API_TEMPLATE, normalize_greenhouse_job
from app.services.sources.lever import fetch_lever_board
from app.utils.method_detector import detect_application_method
from app.utils.security import parse_object_id, utc_now

logger = logging.getLogger(__name__)


def serialize_job(doc: dict[str, Any]) -> dict[str, Any]:
    detected = (
        None
        if doc.get("application_method")
        else detect_application_method(
            description=str(doc.get("description") or ""),
            job_url=str(doc.get("job_url") or ""),
            is_demo=bool(doc.get("is_demo", False)),
        )
    )
    method = doc.get("application_method") or (detected or {}).get("application_method", "UNKNOWN")
    instructions = doc.get("application_instructions") or (detected or {}).get("application_instructions", "")
    verified_email = (
        doc.get("verified_recipient_email")
        if "verified_recipient_email" in doc
        else (detected or {}).get("verified_recipient_email")
    )
    form_url = doc.get("form_url") if "form_url" in doc else (detected or {}).get("form_url")
    requires_form = (
        bool(doc.get("requires_form"))
        if "requires_form" in doc
        else bool((detected or {}).get("requires_form", False))
    )
    requires_email = (
        bool(doc.get("requires_email"))
        if "requires_email" in doc
        else bool((detected or {}).get("requires_email", False))
    )

    return {
        "id": str(doc["_id"]),
        "external_job_id": doc.get("external_job_id", ""),
        "title": doc.get("title", ""),
        "company": doc.get("company", ""),
        "location": doc.get("location", "Unspecified"),
        "description": doc.get("description", ""),
        "requirements": doc.get("requirements", []),
        "employment_type": doc.get("employment_type", "Full-time"),
        "source": doc.get("source", "demo"),
        "ats_type": doc.get("ats_type", "none"),
        "application_method": method,
        "application_instructions": instructions,
        "verified_recipient_email": verified_email,
        "form_url": form_url,
        "requires_form": requires_form,
        "requires_email": requires_email,
        "application_channel": doc.get("application_channel", "demo" if doc.get("is_demo") else "ats_form"),
        "application_email": doc.get("application_email") or verified_email,
        "job_url": doc.get("job_url", ""),
        "is_demo": bool(doc.get("is_demo", False)),
        "is_active": bool(doc.get("is_active", True)),
        "first_seen_at": doc.get("first_seen_at") or doc.get("posted_at"),
        "last_seen_at": doc.get("last_seen_at") or doc.get("posted_at"),
        "posted_at": doc.get("posted_at"),
    }


def _fetch_greenhouse_board(board: str, timeout_seconds: float = 10.0) -> tuple[list[dict[str, Any]], str | None]:
    """Fetch public Greenhouse board via httpx.Client (kept local for clean test mocking)."""
    safe_board = re.sub(r"[^a-zA-Z0-9_\-]", "", board.strip())
    if not safe_board:
        return [], f"Invalid board identifier: {board!r}"

    url = GREENHOUSE_API_TEMPLATE.format(board=safe_board)
    try:
        with httpx.Client(timeout=timeout_seconds, follow_redirects=True) as client:
            response = client.get(url)
            response.raise_for_status()
            payload = response.json()
    except httpx.HTTPError as exc:
        logger.warning("Greenhouse fetch failed for board '%s': %s", safe_board, exc)
        return [], f"Board '{safe_board}' unavailable ({exc.__class__.__name__})"
    except ValueError:
        return [], f"Board '{safe_board}' returned invalid JSON"

    raw_jobs = payload.get("jobs") if isinstance(payload, dict) else None
    if not isinstance(raw_jobs, list):
        return [], f"Board '{safe_board}' returned unexpected payload structure"

    max_items = get_settings().max_jobs_per_source
    selected_items, _skipped = prioritize_and_limit_jobs(raw_jobs, title_key="title", max_items=max_items)
    normalized = [normalize_greenhouse_job(safe_board, item) for item in selected_items]
    return normalized, None


def get_demo_jobs() -> list[dict[str, Any]]:
    """Clearly labeled sample/demo jobs used ONLY when no external board is configured or available."""
    now = datetime.now(timezone.utc)
    return [
        {
            "external_job_id": "demo-backend-001",
            "title": "[DEMO] Backend Python Engineer",
            "company": "ApplyFlow Demo Labs (Sample)",
            "location": "Remote",
            "description": (
                "Sample demonstration listing. Design and maintain REST APIs using Python, FastAPI, "
                "MongoDB, and Docker. Requires 2+ years of experience with backend development, "
                "automated testing with pytest, and Bachelor's degree in Computer Science or related field."
            ),
            "requirements": [
                "Python", "FastAPI", "MongoDB", "REST APIs", "Docker", "Git", "Testing",
                "2+ years of backend engineering experience",
                "Bachelor's degree in Computer Science or equivalent",
            ],
            "employment_type": "Full-time",
            "source": "demo",
            "ats_type": "none",
            "application_channel": "demo",
            "application_email": None,
            "job_url": "https://example.com/applyflow-demo/backend-python-engineer",
            "is_demo": True,
            "is_active": True,
            "posted_at": now,
        },
        {
            "external_job_id": "demo-fullstack-002",
            "title": "[DEMO] Full-Stack Developer (React + FastAPI)",
            "company": "ApplyFlow Demo Studio (Sample)",
            "location": "Bengaluru / Hybrid",
            "description": (
                "Sample demonstration listing. Build user-facing web interfaces in React, TypeScript, "
                "and Tailwind CSS connected to Python FastAPI microservices and PostgreSQL. "
                "Looking for 1+ years of experience and strong Git/CI/CD habits."
            ),
            "requirements": [
                "React", "TypeScript", "Tailwind CSS", "Python", "FastAPI", "PostgreSQL", "Git", "CI/CD",
                "1+ years of full-stack web experience",
            ],
            "employment_type": "Full-time",
            "source": "demo",
            "ats_type": "none",
            "application_channel": "demo",
            "application_email": None,
            "job_url": "https://example.com/applyflow-demo/fullstack-developer",
            "is_demo": True,
            "is_active": True,
            "posted_at": now,
        },
        {
            "external_job_id": "demo-ai-003",
            "title": "[DEMO] Applied AI / LLM Engineer",
            "company": "ApplyFlow Demo Research (Sample)",
            "location": "San Francisco / Remote",
            "description": (
                "Sample demonstration listing. Build evaluation pipelines and intelligent matching "
                "features using Python, LLMs, NLP, and cloud infrastructure on GCP or AWS. "
                "3+ years of experience and Master's degree preferred."
            ),
            "requirements": [
                "Python", "LLMs", "NLP", "Machine Learning", "FastAPI", "GCP", "Docker",
                "3+ years of experience in AI or backend systems",
                "Master's degree preferred",
            ],
            "employment_type": "Full-time",
            "source": "demo",
            "ats_type": "none",
            "application_channel": "demo",
            "application_email": None,
            "job_url": "https://example.com/applyflow-demo/applied-ai-engineer",
            "is_demo": True,
            "is_active": True,
            "posted_at": now,
        },
        {
            "external_job_id": "demo-data-intern-004",
            "title": "[DEMO] Data Engineering Intern",
            "company": "ApplyFlow Demo Analytics (Sample)",
            "location": "Remote",
            "description": (
                "Sample demonstration listing for students and early-career applicants. "
                "Support ETL pipelines using Python, SQL, Pandas, and Apache Airflow. "
                "No prior full-time experience required; familiarity with Git and Data Analysis is a plus."
            ),
            "requirements": ["Python", "SQL", "Pandas", "Data Analysis", "Airflow", "Git"],
            "employment_type": "Internship",
            "source": "demo",
            "ats_type": "none",
            "application_channel": "demo",
            "application_email": None,
            "job_url": "https://example.com/applyflow-demo/data-engineering-intern",
            "is_demo": True,
            "is_active": True,
            "posted_at": now,
        },
        {
            "external_job_id": "demo-cloud-005",
            "title": "[DEMO] Platform & DevOps Engineer",
            "company": "ApplyFlow Demo Cloud (Sample)",
            "location": "New York",
            "description": (
                "Sample demonstration listing. Manage container orchestration and deployment pipelines "
                "with Docker, Kubernetes, AWS, Terraform, and Linux. Requires 4+ years of experience."
            ),
            "requirements": [
                "Docker", "Kubernetes", "AWS", "Terraform", "Linux", "CI/CD",
                "4+ years of infrastructure or DevOps experience",
            ],
            "employment_type": "Full-time",
            "source": "demo",
            "ats_type": "none",
            "application_channel": "demo",
            "application_email": None,
            "job_url": "https://example.com/applyflow-demo/platform-devops-engineer",
            "is_demo": True,
            "is_active": True,
            "posted_at": now,
        },
    ]


def _upsert_jobs_with_tracking(db: Database, jobs: list[dict[str, Any]]) -> dict[str, Any]:
    """
    Upsert normalized jobs with content_hash, dedup_fingerprint, first_seen_at, last_seen_at.
    Returns counts and list of newly inserted real job docs for notification dispatch.
    """
    now = utc_now()
    inserted = 0
    updated = 0
    unchanged = 0
    new_job_docs: list[dict[str, Any]] = []

    for job in jobs:
        filt = {"source": job["source"], "external_job_id": job["external_job_id"]}
        c_hash = compute_content_hash(job)
        fp = compute_dedup_fingerprint(job)
        existing = db.jobs.find_one(filt)

        if not existing:
            doc = dict(job)
            doc["content_hash"] = c_hash
            doc["dedup_fingerprint"] = fp
            doc["first_seen_at"] = now
            doc["last_seen_at"] = now
            doc["is_active"] = True
            res = db.jobs.insert_one(doc)
            doc["_id"] = res.inserted_id
            inserted += 1
            if not doc.get("is_demo"):
                new_job_docs.append(doc)
        elif existing.get("content_hash") != c_hash or not existing.get("is_active", True):
            update_fields = dict(job)
            update_fields["content_hash"] = c_hash
            update_fields["dedup_fingerprint"] = fp
            update_fields["last_seen_at"] = now
            update_fields["first_seen_at"] = existing.get("first_seen_at") or now
            update_fields["is_active"] = True
            db.jobs.update_one({"_id": existing["_id"]}, {"$set": update_fields})
            updated += 1
        else:
            db.jobs.update_one({"_id": existing["_id"]}, {"$set": {"last_seen_at": now}})
            unchanged += 1

    return {
        "inserted": inserted,
        "updated": updated,
        "unchanged": unchanged,
        "new_job_docs": new_job_docs,
    }


def _collect_configured_sources(
    db: Database,
    boards: list[str] | None = None,
    lever_boards: list[str] | None = None,
) -> tuple[list[str], list[str]]:
    """Combine explicit request overrides, enabled DB job_sources, and env defaults."""
    settings = get_settings()
    if boards is not None or lever_boards is not None:
        gh = [b.strip() for b in (boards or []) if b.strip()]
        lv = [b.strip() for b in (lever_boards or []) if b.strip()]
        return gh, lv

    gh_set = list(settings.greenhouse_boards)
    lv_set = list(settings.lever_boards)
    try:
        db_sources = list(db.job_sources.find({"enabled": True}))
        for src in db_sources:
            stype = str(src.get("source_type") or "").lower()
            ident = str(src.get("identifier") or "").strip()
            if stype == "greenhouse" and ident and ident not in gh_set:
                gh_set.append(ident)
            elif stype == "lever" and ident and ident not in lv_set:
                lv_set.append(ident)
    except Exception:
        pass
    return gh_set, lv_set


def sync_jobs(
    db: Database,
    boards: list[str] | None = None,
    lever_boards: list[str] | None = None,
    include_demo_fallback: bool = True,
    trigger: str = "manual",
) -> dict[str, Any]:
    """
    Sync jobs from configured Greenhouse & Lever boards.
    Records a sync_runs audit entry and dispatches deduplicated high-match notifications.
    """
    started_at = utc_now()
    gh_boards, lv_boards = _collect_configured_sources(db, boards=boards, lever_boards=lever_boards)

    fetched_jobs: list[dict[str, Any]] = []
    board_errors: list[str] = []
    boards_succeeded: list[str] = []

    for board in gh_boards:
        board_jobs, err = _fetch_greenhouse_board(board)
        if err:
            board_errors.append(err)
            _record_source_poll(db, "greenhouse", board, ok=False, error=err)
        else:
            boards_succeeded.append(f"greenhouse:{board}")
            fetched_jobs.extend(board_jobs)
            _record_source_poll(db, "greenhouse", board, ok=True, count=len(board_jobs))

    for slug in lv_boards:
        lv_jobs, err = fetch_lever_board(slug)
        if err:
            board_errors.append(err)
            _record_source_poll(db, "lever", slug, ok=False, error=err)
        else:
            boards_succeeded.append(f"lever:{slug}")
            fetched_jobs.extend(lv_jobs)
            _record_source_poll(db, "lever", slug, ok=True, count=len(lv_jobs))

    used_demo_fallback = False
    if not fetched_jobs and include_demo_fallback:
        fetched_jobs = get_demo_jobs()
        used_demo_fallback = True

    tracking = _upsert_jobs_with_tracking(db, fetched_jobs)
    total_in_db = db.jobs.count_documents({"is_active": {"$ne": False}})
    finished_at = utc_now()

    notifications_created = 0
    if tracking["new_job_docs"]:
        try:
            from app.services.notification_service import notify_users_for_new_jobs
            notifications_created = notify_users_for_new_jobs(db, tracking["new_job_docs"])
        except Exception as exc:  # pragma: no cover - defensive
            logger.warning("Notification dispatch skipped: %s", exc)

    run_doc = {
        "trigger": trigger,
        "started_at": started_at,
        "finished_at": finished_at,
        "sources_checked": [f"greenhouse:{b}" for b in gh_boards] + [f"lever:{l}" for l in lv_boards],
        "boards_succeeded": boards_succeeded,
        "board_errors": board_errors,
        "used_demo_fallback": used_demo_fallback,
        "fetched_count": len(fetched_jobs),
        "new_jobs_count": tracking["inserted"],
        "updated_jobs_count": tracking["updated"],
        "unchanged_count": tracking["unchanged"],
        "notifications_created": notifications_created,
    }
    try:
        db.sync_runs.insert_one(run_doc)
    except Exception:  # pragma: no cover
        pass

    return {
        "boards_requested": gh_boards + lv_boards,
        "greenhouse_boards": gh_boards,
        "lever_boards": lv_boards,
        "boards_succeeded": boards_succeeded,
        "board_errors": board_errors,
        "used_demo_fallback": used_demo_fallback,
        "fetched_count": len(fetched_jobs),
        "inserted_count": tracking["inserted"],
        "updated_count": tracking["updated"],
        "unchanged_count": tracking["unchanged"],
        "notifications_created": notifications_created,
        "total_jobs": total_in_db,
        "last_synced_at": finished_at.isoformat(),
    }


def _record_source_poll(
    db: Database,
    source_type: str,
    identifier: str,
    ok: bool,
    count: int = 0,
    error: str | None = None,
) -> None:
    try:
        now = utc_now()
        if ok:
            db.job_sources.update_one(
                {"source_type": source_type, "identifier": identifier},
                {
                    "$set": {
                        "last_polled_at": now,
                        "last_status": f"ok ({count} jobs)",
                        "consecutive_failures": 0,
                    }
                },
            )
        else:
            db.job_sources.update_one(
                {"source_type": source_type, "identifier": identifier},
                {
                    "$set": {"last_polled_at": now, "last_status": error or "error"},
                    "$inc": {"consecutive_failures": 1},
                },
            )
    except Exception:
        pass


def get_last_sync_info(db: Database) -> dict[str, Any] | None:
    cursor = db.sync_runs.find({}).sort("started_at", DESCENDING).limit(1)
    docs = list(cursor)
    if not docs:
        return None
    d = docs[0]
    return {
        "id": str(d["_id"]),
        "trigger": d.get("trigger", "manual"),
        "started_at": d.get("started_at"),
        "finished_at": d.get("finished_at"),
        "sources_checked": d.get("sources_checked", []),
        "boards_succeeded": d.get("boards_succeeded", []),
        "board_errors": d.get("board_errors", []),
        "used_demo_fallback": bool(d.get("used_demo_fallback", False)),
        "new_jobs_count": d.get("new_jobs_count", 0),
        "updated_jobs_count": d.get("updated_jobs_count", 0),
    }


def list_jobs(
    db: Database,
    role: str | None = None,
    location: str | None = None,
    employment_type: str | None = None,
    source: str | None = None,
    limit: int = 50,
    skip: int = 0,
) -> dict[str, Any]:
    query: dict[str, Any] = {"is_active": {"$ne": False}}
    if role and role.strip():
        escaped = re.escape(role.strip())
        query["$or"] = [
            {"title": {"$regex": escaped, "$options": "i"}},
            {"description": {"$regex": escaped, "$options": "i"}},
            {"company": {"$regex": escaped, "$options": "i"}},
        ]
    if location and location.strip():
        query["location"] = {"$regex": re.escape(location.strip()), "$options": "i"}
    if employment_type and employment_type.strip():
        query["employment_type"] = {"$regex": re.escape(employment_type.strip()), "$options": "i"}
    if source and source.strip():
        query["source"] = source.strip().lower()

    total = db.jobs.count_documents(query)
    cursor = db.jobs.find(query).sort("posted_at", DESCENDING).skip(skip).limit(limit)
    items = [serialize_job(doc) for doc in cursor]

    return {
        "items": items,
        "total": total,
        "limit": limit,
        "skip": skip,
    }


def get_job_by_id(db: Database, job_id: str) -> dict[str, Any]:
    return serialize_job(get_raw_job_by_id(db, job_id))


def get_raw_job_by_id(db: Database, job_id: str) -> dict[str, Any]:
    job_oid = parse_object_id(job_id, field_name="job_id")
    doc = db.jobs.find_one({"_id": job_oid})
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Job listing not found.",
        )
    return doc
