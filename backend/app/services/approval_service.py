"""Job approval / rejection service with automatic preparation and guarded workflow queueing."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException, status
from pymongo import DESCENDING
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from app.services.application_service import _serialize_application, prepare_application
from app.services.execution_service import enqueue_execution, record_event
from app.services.job_service import get_raw_job_by_id, serialize_job
from app.utils.security import parse_object_id, utc_now
from app.worker.browser_worker import check_missing_core_fields, is_supported_ats_url


def _serialize_approval(
    doc: dict[str, Any],
    job_doc: dict[str, Any] | None = None,
    application: dict[str, Any] | None = None,
    workflow: dict[str, Any] | None = None,
) -> dict[str, Any]:
    job_summary = None
    if job_doc:
        full_job = serialize_job(job_doc)
        job_summary = {
            "id": full_job["id"],
            "title": full_job["title"],
            "company": full_job["company"],
            "location": full_job["location"],
            "employment_type": full_job["employment_type"],
            "source": full_job["source"],
            "is_demo": full_job["is_demo"],
            "job_url": full_job["job_url"],
        }
    return {
        "id": str(doc["_id"]),
        "user_id": doc["user_id"],
        "job_id": doc["job_id"],
        "status": doc["status"],
        "job": job_summary,
        "application": application,
        "workflow": workflow,
        "created_at": doc["created_at"],
        "updated_at": doc["updated_at"],
    }


def _evaluate_and_route_application(
    db: Database,
    user: dict[str, Any],
    job_doc: dict[str, Any],
    app_data: dict[str, Any],
    authorize_auto_apply: bool | None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """
    Apply safety checks after application preparation:
    - Never auto-queue [DEMO] listings.
    - Never bypass ATS domain allowlist.
    - Pause as Needs User Action when URL is unsupported or required info is missing.
    - Queue browser automation only when authorized AND all safety checks pass.
    """
    user_id = user["id"]
    app_id = app_data["id"]
    app_oid = parse_object_id(app_id, "application_id")
    now = utc_now()

    if job_doc.get("is_demo"):
        return app_data, {
            "stage": "Prepared",
            "queued": False,
            "task_id": None,
            "reason": "Demo listing prepared for review. Automated submission is disabled for [DEMO] jobs.",
        }

    method = app_data.get("application_method", "UNKNOWN")
    if method == "EMAIL":
        return app_data, {
            "stage": "Prepared",
            "queued": False,
            "task_id": None,
            "reason": (
                f"Email application draft prepared for {app_data.get('verified_recipient_email')}. "
                "Review and authorize sending in Applications."
            ),
        }

    if method in {"MANUAL", "UNKNOWN"}:
        reason = (
            app_data.get("application_instructions")
            or "Employer portal requires manual application. Use the prepared cover letter and resume."
        )
        db.applications.update_one(
            {"_id": app_oid, "user_id": user_id},
            {"$set": {"status": "Needs User Action", "last_error": reason, "updated_at": now}},
        )
        record_event(db, app_id, user_id, "paused", reason, {"reason_code": method.lower()})
        updated_doc = db.applications.find_one({"_id": app_oid, "user_id": user_id})
        return _serialize_application(updated_doc, job_doc), {
            "stage": "Needs User Action",
            "queued": False,
            "task_id": None,
            "reason": reason,
        }

    job_url = str(app_data.get("form_url") or job_doc.get("job_url") or "")
    if method != "GOOGLE_FORM" and not is_supported_ats_url(job_url):
        reason = (
            "This employer portal URL is outside the supported Greenhouse/Lever automation allowlist. "
            "Please apply manually using the prepared cover letter and resume."
        )
        db.applications.update_one(
            {"_id": app_oid, "user_id": user_id},
            {"$set": {"status": "Needs User Action", "last_error": reason, "updated_at": now}},
        )
        record_event(db, app_id, user_id, "paused", reason, {"reason_code": "unsupported_domain"})
        updated_doc = db.applications.find_one({"_id": app_oid, "user_id": user_id})
        return _serialize_application(updated_doc, job_doc), {
            "stage": "Needs User Action",
            "queued": False,
            "task_id": None,
            "reason": reason,
        }

    profile = db.profiles.find_one({"user_id": user_id})
    missing_fields = check_missing_core_fields(profile, user.get("email", ""))
    if missing_fields:
        reason = "Missing required contact information before browser automation can run."
        db.applications.update_one(
            {"_id": app_oid, "user_id": user_id},
            {
                "$set": {
                    "status": "Needs User Action",
                    "pending_questions": missing_fields,
                    "last_error": reason,
                    "updated_at": now,
                }
            },
        )
        record_event(
            db,
            app_id,
            user_id,
            "paused",
            reason,
            {"reason_code": "missing_core_fields", "fields": [m["key"] for m in missing_fields]},
        )
        updated_doc = db.applications.find_one({"_id": app_oid, "user_id": user_id})
        return _serialize_application(updated_doc, job_doc), {
            "stage": "Needs User Action",
            "queued": False,
            "task_id": None,
            "reason": reason,
        }

    # Check explicit user authorization before queueing automated execution.
    auto_prefs = (profile or {}).get("automation_preferences") or {}
    is_authorized = (
        authorize_auto_apply
        if authorize_auto_apply is not None
        else bool(auto_prefs.get("auto_execute_on_approve", False))
    )

    if is_authorized:
        try:
            task = enqueue_execution(db=db, user_id=user_id, application_id=app_id)
            updated_doc = db.applications.find_one({"_id": app_oid, "user_id": user_id})
            return _serialize_application(updated_doc, job_doc), {
                "stage": "Preparing",
                "queued": True,
                "task_id": task["task_id"],
                "reason": "Application prepared and queued for automated execution.",
            }
        except HTTPException as exc:
            return app_data, {
                "stage": app_data.get("status", "Prepared"),
                "queued": False,
                "task_id": None,
                "reason": str(exc.detail),
            }

    # All safety checks passed, awaiting user's explicit execution authorization.
    db.applications.update_one(
        {"_id": app_oid, "user_id": user_id},
        {"$set": {"status": "Ready for Automation", "updated_at": now}},
    )
    record_event(
        db,
        app_id,
        user_id,
        "ready_for_automation",
        "All pre-flight safety checks passed. Ready for authorized browser automation.",
    )
    updated_doc = db.applications.find_one({"_id": app_oid, "user_id": user_id})
    return _serialize_application(updated_doc, job_doc), {
        "stage": "Ready for Automation",
        "queued": False,
        "task_id": None,
        "reason": "All safety checks passed. Authorize automation in Applications or enable auto-apply in Profile preferences.",
    }


def record_approval(
    db: Database,
    user_id: str,
    job_id: str,
    decision: str,
    *,
    user: dict[str, Any] | None = None,
    auto_prepare: bool = True,
    authorize_auto_apply: bool | None = None,
) -> dict[str, Any]:
    """
    Record an approval or rejection decision for a user and job.
    On approval with auto_prepare=True, automatically prepares application materials
    and routes safely to Ready for Automation / Queued / Needs User Action.
    Prevents duplicate approvals and duplicate applications.
    """
    job_doc = get_raw_job_by_id(db, job_id)
    canonical_job_id = str(job_doc["_id"])

    existing = db.approvals.find_one({"user_id": user_id, "job_id": canonical_job_id})
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"You have already recorded a decision ('{existing['status']}') for this job.",
        )

    now = utc_now()
    approval_doc = {
        "user_id": user_id,
        "job_id": canonical_job_id,
        "status": decision,
        "created_at": now,
        "updated_at": now,
    }
    try:
        result = db.approvals.insert_one(approval_doc)
    except DuplicateKeyError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A decision for this job already exists.",
        ) from exc

    approval_doc["_id"] = result.inserted_id

    app_data: dict[str, Any] | None = None
    workflow: dict[str, Any] | None = None

    if decision == "approved" and auto_prepare:
        actor = user or db.users.find_one({"_id": parse_object_id(user_id, "user_id")}) or {"id": user_id, "name": "", "email": ""}
        if "id" not in actor:
            actor = {"id": str(actor.get("_id", user_id)), "name": actor.get("name", ""), "email": actor.get("email", "")}

        existing_app = db.applications.find_one({"user_id": user_id, "job_id": canonical_job_id})
        if existing_app:
            app_data = _serialize_application(existing_app, job_doc)
            workflow = {
                "stage": app_data["status"],
                "queued": False,
                "task_id": None,
                "reason": "Existing application reused; duplicate prevented.",
            }
        else:
            app_data = prepare_application(db=db, user=actor, job_id=canonical_job_id)
            record_event(
                db,
                application_id=app_data["id"],
                user_id=user_id,
                event_type="prepared",
                message=f"Application materials automatically prepared on approval ({app_data['generation_mode']}).",
            )
            app_data, workflow = _evaluate_and_route_application(
                db=db,
                user=actor,
                job_doc=job_doc,
                app_data=app_data,
                authorize_auto_apply=authorize_auto_apply,
            )

    return _serialize_approval(approval_doc, job_doc, application=app_data, workflow=workflow)


def list_user_approvals(
    db: Database,
    user_id: str,
    decision_filter: str | None = None,
) -> list[dict[str, Any]]:
    """Return authenticated user's approval history enriched with job summaries."""
    query: dict[str, Any] = {"user_id": user_id}
    if decision_filter and decision_filter.strip().lower() in {"approved", "rejected"}:
        query["status"] = decision_filter.strip().lower()

    approvals = list(db.approvals.find(query).sort("updated_at", DESCENDING))
    results: list[dict[str, Any]] = []
    for doc in approvals:
        job_doc = None
        try:
            job_doc = db.jobs.find_one({"_id": parse_object_id(doc["job_id"], "job_id")})
        except HTTPException:
            job_doc = None
        results.append(_serialize_approval(doc, job_doc))
    return results
