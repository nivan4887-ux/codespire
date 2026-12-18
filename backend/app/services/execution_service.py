"""Durable MongoDB-backed execution queue and immutable application event audit trail."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

from fastapi import HTTPException, status
from pymongo import ASCENDING, ReturnDocument
from pymongo.database import Database

from app.config import get_settings
from app.services.notification_service import create_notification
from app.utils.security import parse_object_id, utc_now


def record_event(
    db: Database,
    application_id: str,
    user_id: str,
    event_type: str,
    message: str,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Append an immutable audit event for an application."""
    doc = {
        "application_id": application_id,
        "user_id": user_id,
        "event_type": event_type,
        "message": message,
        "metadata": metadata or {},
        "created_at": utc_now(),
    }
    res = db.execution_events.insert_one(doc)
    doc["_id"] = res.inserted_id
    return _serialize_event(doc)


def _serialize_event(doc: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(doc["_id"]),
        "application_id": doc["application_id"],
        "user_id": doc["user_id"],
        "event_type": doc["event_type"],
        "message": doc["message"],
        "metadata": doc.get("metadata", {}),
        "created_at": doc["created_at"],
    }


def list_application_events(db: Database, user_id: str, application_id: str) -> list[dict[str, Any]]:
    app_oid = parse_object_id(application_id, field_name="application_id")
    app_doc = db.applications.find_one({"_id": app_oid, "user_id": user_id})
    if not app_doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found.")
    cursor = db.execution_events.find(
        {"application_id": str(app_oid), "user_id": user_id}
    ).sort("created_at", ASCENDING)
    return [_serialize_event(d) for d in cursor]


def enqueue_execution(
    db: Database,
    user_id: str,
    application_id: str,
    answers: dict[str, str] | None = None,
) -> dict[str, Any]:
    """
    Enqueue a Playwright or Gmail execution task for an already-approved, non-demo application.
    Enforces daily rate limit, active-job check, and duplicate-task protection.
    """
    settings = get_settings()
    app_oid = parse_object_id(application_id, field_name="application_id")
    app_doc = db.applications.find_one({"_id": app_oid, "user_id": user_id})
    if not app_doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found.")

    job_oid = parse_object_id(app_doc["job_id"], field_name="job_id")
    job_doc = db.jobs.find_one({"_id": job_oid})
    if not job_doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Associated job not found.")

    if job_doc.get("is_demo"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="[DEMO] listings cannot be submitted via automated execution.",
        )

    if app_doc.get("status") == "Submitted" and app_doc.get("submission_verified"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This application has already been verified as submitted.",
        )

    approval = db.approvals.find_one({"user_id": user_id, "job_id": str(job_oid)})
    if not approval or approval.get("status") != "approved":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Job must be approved before automated execution can be queued.",
        )

    # Check active duplicate task
    existing_active = db.execution_jobs.find_one(
        {
            "application_id": str(app_oid),
            "status": {"$in": ["pending", "claimed"]},
        }
    )
    if existing_active:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An execution task for this application is already queued or running.",
        )

    # Enforce per-user daily cap
    day_ago = utc_now() - timedelta(days=1)
    recent_runs = db.execution_jobs.count_documents(
        {
            "user_id": user_id,
            "created_at": {"$gte": day_ago},
            "status": {"$in": ["pending", "claimed", "completed"]},
        }
    )
    if recent_runs >= settings.max_auto_applies_per_day:
        raise HTTPException(
            status_code=429,
            detail=f"Daily automated execution limit ({settings.max_auto_applies_per_day}) reached.",
        )

    channel = job_doc.get("application_channel", "ats_form")
    task_type = "gmail_send" if channel == "email" else "playwright_submit"
    now = utc_now()

    exec_doc = {
        "user_id": user_id,
        "application_id": str(app_oid),
        "job_id": str(job_oid),
        "task_type": task_type,
        "status": "pending",
        "attempts": 0,
        "max_attempts": 2,
        "locked_by": None,
        "locked_until": None,
        "pause_reason": None,
        "payload": {"user_answers": answers or {}},
        "created_at": now,
        "updated_at": now,
    }
    res = db.execution_jobs.insert_one(exec_doc)
    exec_doc["_id"] = res.inserted_id

    db.applications.update_one(
        {"_id": app_oid, "user_id": user_id},
        {
            "$set": {
                "status": "Preparing",
                "submission_channel": channel,
                "pending_questions": [],
                "last_error": None,
                "updated_at": now,
            }
        },
    )
    record_event(
        db,
        application_id=str(app_oid),
        user_id=user_id,
        event_type="queued",
        message=f"Queued {task_type} execution task.",
        metadata={"task_id": str(res.inserted_id), "channel": channel},
    )

    return {
        "task_id": str(res.inserted_id),
        "application_id": str(app_oid),
        "task_type": task_type,
        "status": "pending",
        "application_status": "Preparing",
    }


def claim_next_execution_job(db: Database, worker_id: str | None = None) -> dict[str, Any] | None:
    """Atomically claim the oldest pending (or expired-lease) execution job."""
    now = utc_now()
    wid = worker_id or f"worker-{uuid.uuid4().hex[:8]}"
    lock_until = now + timedelta(minutes=5)

    doc = db.execution_jobs.find_one_and_update(
        {
            "$or": [
                {"status": "pending"},
                {"status": "claimed", "locked_until": {"$lt": now}},
            ]
        },
        {
            "$set": {
                "status": "claimed",
                "locked_by": wid,
                "locked_until": lock_until,
                "updated_at": now,
            },
            "$inc": {"attempts": 1},
        },
        sort=[("created_at", ASCENDING)],
        return_document=ReturnDocument.AFTER,
    )
    return doc


def cancel_execution(db: Database, user_id: str, application_id: str) -> dict[str, Any]:
    app_oid = parse_object_id(application_id, field_name="application_id")
    app_doc = db.applications.find_one({"_id": app_oid, "user_id": user_id})
    if not app_doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found.")

    now = utc_now()
    updated = db.execution_jobs.update_many(
        {
            "application_id": str(app_oid),
            "user_id": user_id,
            "status": {"$in": ["pending", "paused"]},
        },
        {"$set": {"status": "cancelled", "updated_at": now}},
    )
    record_event(
        db,
        application_id=str(app_oid),
        user_id=user_id,
        event_type="cancelled",
        message="Execution cancelled by user.",
    )
    return {"application_id": str(app_oid), "cancelled_tasks": int(updated.modified_count)}


def finalize_execution_result(
    db: Database,
    exec_job: dict[str, Any],
    outcome: str,
    message: str,
    *,
    confirmation_reference: str | None = None,
    confirmation_url: str | None = None,
    confirmation_message_id: str | None = None,
    pending_questions: list[dict[str, Any]] | None = None,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Apply a worker outcome strictly enforcing submission verification rules.
    outcome must be one of: "submitted", "needs_user_action", "failed".
    """
    now = utc_now()
    app_id = exec_job["application_id"]
    user_id = exec_job["user_id"]
    app_oid = parse_object_id(app_id, field_name="application_id")

    if outcome == "submitted":
        has_evidence = bool(
            confirmation_reference or confirmation_url or confirmation_message_id
        )
        if not has_evidence:
            # Strict safeguard: NEVER mark Submitted without verifiable confirmation evidence.
            outcome = "needs_user_action"
            message = (
                "Submission could not be automatically verified (no confirmation reference returned). "
                "Please verify on the employer portal before marking as Submitted."
            )

    if outcome == "submitted":
        db.execution_jobs.update_one(
            {"_id": exec_job["_id"]},
            {"$set": {"status": "completed", "updated_at": now}},
        )
        db.applications.update_one(
            {"_id": app_oid},
            {
                "$set": {
                    "status": "Submitted",
                    "submission_verified": True,
                    "confirmation_reference": confirmation_reference,
                    "confirmation_url": confirmation_url,
                    "confirmation_message_id": confirmation_message_id,
                    "submitted_at": now,
                    "last_error": None,
                    "pending_questions": [],
                    "updated_at": now,
                }
            },
        )
        record_event(db, app_id, user_id, "submitted_verified", message, metadata)
        create_notification(
            db=db,
            user_id=user_id,
            notif_type="application_submitted",
            title="Application submitted & verified",
            message=message,
            dedup_key=f"app_submitted:{app_id}",
            job_id=exec_job.get("job_id"),
            application_id=app_id,
        )
    elif outcome == "needs_user_action":
        db.execution_jobs.update_one(
            {"_id": exec_job["_id"]},
            {"$set": {"status": "paused", "pause_reason": message, "updated_at": now}},
        )
        db.applications.update_one(
            {"_id": app_oid},
            {
                "$set": {
                    "status": "Needs User Action",
                    "pending_questions": pending_questions or [],
                    "last_error": message,
                    "updated_at": now,
                }
            },
        )
        record_event(db, app_id, user_id, "paused", message, metadata)
        create_notification(
            db=db,
            user_id=user_id,
            notif_type="action_required",
            title="Action needed to finish application",
            message=message,
            dedup_key=f"app_paused:{app_id}:{exec_job.get('attempts', 1)}",
            job_id=exec_job.get("job_id"),
            application_id=app_id,
        )
    else:
        db.execution_jobs.update_one(
            {"_id": exec_job["_id"]},
            {"$set": {"status": "failed", "pause_reason": message, "updated_at": now}},
        )
        db.applications.update_one(
            {"_id": app_oid},
            {"$set": {"status": "Failed", "last_error": message, "updated_at": now}},
        )
        record_event(db, app_id, user_id, "failed", message, metadata)
        create_notification(
            db=db,
            user_id=user_id,
            notif_type="application_failed",
            title="Application execution failed",
            message=message,
            dedup_key=f"app_failed:{app_id}:{exec_job.get('attempts', 1)}",
            job_id=exec_job.get("job_id"),
            application_id=app_id,
        )

    return {"application_id": app_id, "outcome": outcome, "message": message}
