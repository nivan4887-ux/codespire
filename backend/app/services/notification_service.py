"""In-app notification service with strict duplicate prevention."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException, status
from pymongo import DESCENDING
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from app.services.resume_service import get_latest_user_resume
from app.utils.scoring import compute_deterministic_match
from app.utils.security import parse_object_id, utc_now


def _serialize_notification(doc: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(doc["_id"]),
        "user_id": doc["user_id"],
        "type": doc.get("type", "info"),
        "title": doc.get("title", ""),
        "message": doc.get("message", ""),
        "job_id": doc.get("job_id"),
        "application_id": doc.get("application_id"),
        "match_score": doc.get("match_score"),
        "company": doc.get("company"),
        "role_title": doc.get("role_title"),
        "read": bool(doc.get("read", False)),
        "created_at": doc["created_at"],
    }


def create_notification(
    db: Database,
    user_id: str,
    notif_type: str,
    title: str,
    message: str,
    dedup_key: str,
    job_id: str | None = None,
    application_id: str | None = None,
    match_score: float | None = None,
    company: str | None = None,
    role_title: str | None = None,
) -> bool:
    """Insert a notification idempotently. Returns True if newly created."""
    doc = {
        "user_id": user_id,
        "type": notif_type,
        "title": title,
        "message": message,
        "dedup_key": dedup_key,
        "job_id": job_id,
        "application_id": application_id,
        "match_score": match_score,
        "company": company,
        "role_title": role_title,
        "read": False,
        "created_at": utc_now(),
    }
    try:
        db.notifications.insert_one(doc)
        return True
    except DuplicateKeyError:
        return False


def notify_users_for_new_jobs(db: Database, new_job_docs: list[dict[str, Any]]) -> int:
    """Match newly discovered live jobs against user profiles and emit high-priority alerts."""
    created_count = 0
    profiles = list(db.profiles.find({}))
    for profile in profiles:
        user_id = profile.get("user_id")
        if not user_id:
            continue
        auto_prefs = profile.get("automation_preferences") or {}
        min_score = float(auto_prefs.get("min_match_score_to_notify", 70.0))

        latest_resume = get_latest_user_resume(db, user_id)
        resume_skills = list((latest_resume or {}).get("skills_extracted") or [])
        resume_text = str((latest_resume or {}).get("extracted_text") or "")

        for job in new_job_docs:
            if job.get("is_demo"):
                continue
            match = compute_deterministic_match(
                profile=profile,
                resume_skills=resume_skills,
                resume_text=resume_text,
                job=job,
            )
            if not match["hard_eligibility_passed"] or match["match_score"] < min_score:
                continue

            job_id = str(job["_id"])
            title_clean = str(job.get("title") or "New role")
            company = str(job.get("company") or "Employer")
            created = create_notification(
                db=db,
                user_id=user_id,
                notif_type="new_high_match",
                title=f"High-priority match: {title_clean}",
                message=(
                    f"{company} — {match['match_score']:.0f}% suitability score "
                    f"({match['priority_tier']}). {match['explanation']}"
                ),
                dedup_key=f"new_high_match:{job_id}",
                job_id=job_id,
                match_score=match["match_score"],
                company=company,
                role_title=title_clean,
            )
            if created:
                created_count += 1
    return created_count


def list_notifications(
    db: Database,
    user_id: str,
    unread_only: bool = False,
    limit: int = 50,
) -> dict[str, Any]:
    query: dict[str, Any] = {"user_id": user_id}
    if unread_only:
        query["read"] = False

    docs = list(db.notifications.find(query).sort("created_at", DESCENDING).limit(limit))
    unread_count = db.notifications.count_documents({"user_id": user_id, "read": False})
    return {
        "items": [_serialize_notification(d) for d in docs],
        "total": len(docs),
        "unread_count": unread_count,
    }


def mark_notification_read(db: Database, user_id: str, notification_id: str) -> dict[str, Any]:
    oid = parse_object_id(notification_id, field_name="notification_id")
    existing = db.notifications.find_one({"_id": oid, "user_id": user_id})
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found.")
    db.notifications.update_one({"_id": oid, "user_id": user_id}, {"$set": {"read": True}})
    updated = db.notifications.find_one({"_id": oid, "user_id": user_id})
    return _serialize_notification(updated)


def mark_all_notifications_read(db: Database, user_id: str) -> int:
    result = db.notifications.update_many(
        {"user_id": user_id, "read": False},
        {"$set": {"read": True}},
    )
    return int(result.modified_count)
