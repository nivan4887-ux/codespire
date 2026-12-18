"""Application preparation and tracking service."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException, status
from pymongo import DESCENDING
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from app.services.ai_service import generate_application_materials
from app.services.job_service import get_raw_job_by_id, serialize_job
from app.services.resume_service import get_latest_user_resume
from app.utils.method_detector import detect_application_method
from app.utils.scoring import compute_deterministic_match
from app.utils.security import parse_object_id, utc_now


def _serialize_application(doc: dict[str, Any], job_doc: dict[str, Any] | None = None) -> dict[str, Any]:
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
            "application_method": full_job.get("application_method", "UNKNOWN"),
            "requires_form": full_job.get("requires_form", False),
            "requires_email": full_job.get("requires_email", False),
        }
    return {
        "id": str(doc["_id"]),
        "user_id": doc["user_id"],
        "job_id": doc["job_id"],
        "status": doc["status"],
        "tailored_resume": doc.get("tailored_resume", ""),
        "cover_letter": doc.get("cover_letter", ""),
        "generation_mode": doc.get("generation_mode", "template"),
        "application_method": doc.get("application_method")
        or (job_summary or {}).get("application_method", "UNKNOWN"),
        "application_instructions": doc.get("application_instructions", ""),
        "verified_recipient_email": doc.get("verified_recipient_email"),
        "form_url": doc.get("form_url"),
        "form_status": doc.get("form_status", "not_required"),
        "form_submission_evidence": doc.get("form_submission_evidence"),
        "email_status": doc.get("email_status", "not_required"),
        "email_subject": doc.get("email_subject"),
        "email_body": doc.get("email_body"),
        "email_sent_at": doc.get("email_sent_at"),
        "resume_attachment_id": doc.get("resume_attachment_id"),
        "resume_attachment_filename": doc.get("resume_attachment_filename"),
        "submission_channel": doc.get("submission_channel", "manual"),
        "submission_verified": bool(doc.get("submission_verified", False)),
        "confirmation_reference": doc.get("confirmation_reference"),
        "confirmation_url": doc.get("confirmation_url"),
        "confirmation_message_id": doc.get("confirmation_message_id"),
        "submitted_at": doc.get("submitted_at"),
        "pending_questions": doc.get("pending_questions", []),
        "last_error": doc.get("last_error"),
        "job": job_summary,
        "created_at": doc["created_at"],
        "updated_at": doc["updated_at"],
    }


def prepare_application(
    db: Database,
    user: dict[str, Any],
    job_id: str,
) -> dict[str, Any]:
    """
    Prepare tailored resume content and cover letter for a previously approved job.
    Never automatically submits applications.
    """
    user_id = user["id"]
    job_doc = get_raw_job_by_id(db, job_id)
    canonical_job_id = str(job_doc["_id"])

    approval = db.approvals.find_one({"user_id": user_id, "job_id": canonical_job_id})
    if not approval:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Job must be approved before preparing an application.",
        )
    if approval.get("status") != "approved":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot prepare application for a job with approval status '{approval.get('status')}'.",
        )

    existing_app = db.applications.find_one({"user_id": user_id, "job_id": canonical_job_id})
    if existing_app:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An application has already been prepared for this job.",
        )

    profile = db.profiles.find_one({"user_id": user_id})
    latest_resume = get_latest_user_resume(db, user_id)
    resume_skills = list((latest_resume or {}).get("skills_extracted") or [])
    resume_text = str((latest_resume or {}).get("extracted_text") or "")

    match_doc = db.job_matches.find_one({"user_id": user_id, "job_id": canonical_job_id})
    if not match_doc:
        match_doc = compute_deterministic_match(
            profile=profile,
            resume_skills=resume_skills,
            resume_text=resume_text,
            job=job_doc,
        )

    tailored_resume, cover_letter, generation_mode = generate_application_materials(
        user_name=user.get("name", ""),
        profile=profile,
        resume_text=resume_text,
        resume_skills=resume_skills,
        job=job_doc,
        match_data=match_doc,
    )

    detected = detect_application_method(
        description=str(job_doc.get("description") or ""),
        job_url=str(job_doc.get("job_url") or ""),
        is_demo=bool(job_doc.get("is_demo", False)),
    )
    method = job_doc.get("application_method") or detected["application_method"]
    requires_form = bool(job_doc.get("requires_form", detected["requires_form"]))
    requires_email = bool(job_doc.get("requires_email", detected["requires_email"]))
    verified_email = job_doc.get("verified_recipient_email") or detected["verified_recipient_email"]

    # Intelligent email generation: ONLY build email subject/body when email is required.
    email_subject = None
    email_body = None
    email_status = "not_required"
    if requires_email:
        full_name = (profile or {}).get("full_name") or user.get("name") or "Candidate"
        clean_title = str(job_doc.get("title") or "Role").replace("[DEMO] ", "").strip()
        email_subject = f"Application for {clean_title} — {full_name}"
        email_body = cover_letter
        email_status = "pending_form_completion" if requires_form else "pending_authorization"

    now = utc_now()
    app_doc = {
        "user_id": user_id,
        "job_id": canonical_job_id,
        "status": "Prepared",
        "tailored_resume": tailored_resume,
        "cover_letter": cover_letter,
        "generation_mode": generation_mode,
        "application_method": method,
        "application_instructions": job_doc.get("application_instructions") or detected["application_instructions"],
        "verified_recipient_email": verified_email,
        "form_url": job_doc.get("form_url") or detected["form_url"],
        "form_status": "pending" if requires_form else "not_required",
        "form_submission_evidence": None,
        "email_status": email_status,
        "email_subject": email_subject,
        "email_body": email_body,
        "email_sent_at": None,
        "resume_attachment_id": str(latest_resume["_id"]) if latest_resume else None,
        "resume_attachment_filename": (latest_resume or {}).get("filename"),
        "submission_channel": detected["application_channel"],
        "submission_verified": False,
        "created_at": now,
        "updated_at": now,
    }

    try:
        result = db.applications.insert_one(app_doc)
    except DuplicateKeyError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An application has already been prepared for this job.",
        ) from exc

    app_doc["_id"] = result.inserted_id
    return _serialize_application(app_doc, job_doc)


def list_user_applications(db: Database, user_id: str) -> list[dict[str, Any]]:
    """List all applications belonging to the authenticated user."""
    apps = list(db.applications.find({"user_id": user_id}).sort("updated_at", DESCENDING))
    results: list[dict[str, Any]] = []
    for doc in apps:
        job_doc = None
        try:
            job_doc = db.jobs.find_one({"_id": parse_object_id(doc["job_id"], "job_id")})
        except HTTPException:
            job_doc = None
        results.append(_serialize_application(doc, job_doc))
    return results


def get_user_application(db: Database, user_id: str, application_id: str) -> dict[str, Any]:
    """Fetch a single application belonging to the authenticated user."""
    app_oid = parse_object_id(application_id, field_name="application_id")
    doc = db.applications.find_one({"_id": app_oid, "user_id": user_id})
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Application not found.",
        )

    job_doc = None
    try:
        job_doc = db.jobs.find_one({"_id": parse_object_id(doc["job_id"], "job_id")})
    except HTTPException:
        job_doc = None
    return _serialize_application(doc, job_doc)


def update_application_status(
    db: Database,
    user_id: str,
    application_id: str,
    new_status: str,
) -> dict[str, Any]:
    """Update tracking status for an application owned by the authenticated user."""
    app_oid = parse_object_id(application_id, field_name="application_id")
    existing = db.applications.find_one({"_id": app_oid, "user_id": user_id})
    if not existing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Application not found.",
        )

    now = utc_now()
    db.applications.update_one(
        {"_id": app_oid, "user_id": user_id},
        {"$set": {"status": new_status, "updated_at": now}},
    )
    updated = db.applications.find_one({"_id": app_oid, "user_id": user_id})
    job_doc = None
    try:
        job_doc = db.jobs.find_one({"_id": parse_object_id(updated["job_id"], "job_id")})
    except HTTPException:
        job_doc = None
    return _serialize_application(updated, job_doc)
