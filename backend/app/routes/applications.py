"""Application preparation, automation execution, email draft/send, and tracking endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from pymongo.database import Database

from app.database import get_database
from app.dependencies import get_current_user, success_response
from app.models.application import (
    ApplicationResumeRequest,
    ApplicationStatusUpdateRequest,
    EmailSendRequest,
)
from app.services.application_service import (
    get_user_application,
    list_user_applications,
    prepare_application,
    update_application_status,
)
from app.services.execution_service import (
    cancel_execution,
    enqueue_execution,
    list_application_events,
    record_event,
)
from app.services.gmail_service import build_email_draft, send_authorized_gmail
from app.services.resume_service import get_latest_user_resume
from app.utils.security import parse_object_id, utc_now

router = APIRouter(prefix="/applications", tags=["Applications"])


@router.post(
    "/prepare/{job_id}",
    status_code=status.HTTP_201_CREATED,
    summary="Prepare tailored resume and cover letter for an approved job",
)
def prepare_application_endpoint(
    job_id: str,
    current_user: dict = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> dict:
    application = prepare_application(db=db, user=current_user, job_id=job_id)
    record_event(
        db,
        application_id=application["id"],
        user_id=current_user["id"],
        event_type="prepared",
        message=f"Application materials prepared ({application['generation_mode']}).",
    )
    return success_response(
        message="Application materials prepared for your review.",
        data=application,
    )


@router.get("", summary="List all prepared and tracked applications")
def list_applications_endpoint(
    current_user: dict = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> dict:
    applications = list_user_applications(db=db, user_id=current_user["id"])
    return success_response(
        message="Applications retrieved successfully",
        data={"items": applications, "total": len(applications)},
    )


@router.get("/{application_id}", summary="Get details for a single application")
def get_application_endpoint(
    application_id: str,
    current_user: dict = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> dict:
    application = get_user_application(
        db=db,
        user_id=current_user["id"],
        application_id=application_id,
    )
    return success_response(message="Application retrieved successfully", data=application)


@router.patch("/{application_id}/status", summary="Update application tracking status")
def update_application_status_endpoint(
    application_id: str,
    payload: ApplicationStatusUpdateRequest,
    current_user: dict = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> dict:
    application = update_application_status(
        db=db,
        user_id=current_user["id"],
        application_id=application_id,
        new_status=payload.status,
    )
    record_event(
        db,
        application_id=application_id,
        user_id=current_user["id"],
        event_type="status_updated",
        message=f"Status manually updated to '{payload.status}'.",
    )
    return success_response(
        message=f"Application status updated to '{payload.status}'",
        data=application,
    )


@router.post("/{application_id}/execute", summary="Queue automated Playwright or Gmail execution")
def execute_application_endpoint(
    application_id: str,
    current_user: dict = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> dict:
    task = enqueue_execution(db=db, user_id=current_user["id"], application_id=application_id)
    return success_response(
        message="Execution task queued. Worker will pause if user input or verification is required.",
        data=task,
    )


@router.post("/{application_id}/resume", summary="Supply missing answers and resume execution")
def resume_application_endpoint(
    application_id: str,
    payload: ApplicationResumeRequest,
    current_user: dict = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> dict:
    task = enqueue_execution(
        db=db,
        user_id=current_user["id"],
        application_id=application_id,
        answers=payload.answers,
    )
    return success_response(
        message="User responses saved and execution re-queued.",
        data=task,
    )


@router.post("/{application_id}/cancel", summary="Cancel queued or paused execution tasks")
def cancel_application_endpoint(
    application_id: str,
    current_user: dict = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> dict:
    result = cancel_execution(db=db, user_id=current_user["id"], application_id=application_id)
    return success_response(message="Execution cancelled.", data=result)


@router.get("/{application_id}/events", summary="List immutable execution audit events")
def get_application_events_endpoint(
    application_id: str,
    current_user: dict = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> dict:
    events = list_application_events(db=db, user_id=current_user["id"], application_id=application_id)
    return success_response(
        message="Application events retrieved successfully",
        data={"items": events, "total": len(events)},
    )


@router.get("/{application_id}/email-draft", summary="Preview email draft ONLY when email application is required")
def get_email_draft_endpoint(
    application_id: str,
    current_user: dict = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> dict:
    app_oid = parse_object_id(application_id, "application_id")
    app_doc = db.applications.find_one({"_id": app_oid, "user_id": current_user["id"]})
    if not app_doc:
        raise HTTPException(status_code=404, detail="Application not found.")
    job_doc = db.jobs.find_one({"_id": parse_object_id(app_doc["job_id"], "job_id")})
    if not job_doc:
        raise HTTPException(status_code=404, detail="Associated job not found.")

    method = app_doc.get("application_method") or job_doc.get("application_method") or "UNKNOWN"
    requires_email = method in {"EMAIL", "FORM_THEN_EMAIL"}
    if not requires_email:
        return success_response(
            message="Email application is not required for this job.",
            data={
                "required": False,
                "application_method": method,
                "to": "",
                "subject": "",
                "body": "",
                "attachment_filename": None,
                "attachment_available": False,
                "is_demo_job": bool(job_doc.get("is_demo", False)),
                "sent": False,
            },
        )

    profile = db.profiles.find_one({"user_id": current_user["id"]})
    resume_doc = get_latest_user_resume(db, current_user["id"])
    draft = build_email_draft(current_user.get("name", ""), profile, job_doc, app_doc, resume_doc)
    draft["required"] = True
    draft["application_method"] = method
    draft["to"] = app_doc.get("verified_recipient_email") or draft["to"]
    draft["subject"] = app_doc.get("email_subject") or draft["subject"]
    draft["body"] = app_doc.get("email_body") or draft["body"]
    draft["sent"] = app_doc.get("email_status") == "sent"
    draft["message_id"] = app_doc.get("confirmation_message_id")
    draft["form_completed"] = app_doc.get("form_status") == "completed"
    return success_response(message="Email draft preview generated (not sent)", data=draft)


@router.post("/{application_id}/email-send", summary="Send authorized application email via Gmail OAuth")
def send_email_application_endpoint(
    application_id: str,
    payload: EmailSendRequest,
    current_user: dict = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> dict:
    app_oid = parse_object_id(application_id, "application_id")
    app_doc = db.applications.find_one({"_id": app_oid, "user_id": current_user["id"]})
    if not app_doc:
        raise HTTPException(status_code=404, detail="Application not found.")
    job_doc = db.jobs.find_one({"_id": parse_object_id(app_doc["job_id"], "job_id")})
    if not job_doc:
        raise HTTPException(status_code=404, detail="Associated job not found.")
    if job_doc.get("is_demo"):
        raise HTTPException(status_code=400, detail="[DEMO] listings cannot be sent via email.")

    # Prevent duplicate email sends
    if app_doc.get("email_status") == "sent" or app_doc.get("confirmation_message_id"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An application email has already been sent and verified for this job.",
        )

    # Require explicit user authorization
    if not payload.authorized:
        raise HTTPException(
            status_code=400,
            detail="Explicit send authorization is required before sending an application email.",
        )

    # Enforce FORM_THEN_EMAIL ordering: never email before required form is completed
    method = app_doc.get("application_method") or job_doc.get("application_method") or "UNKNOWN"
    if method == "FORM_THEN_EMAIL" and app_doc.get("form_status") != "completed":
        raise HTTPException(
            status_code=400,
            detail="Complete and verify the required application form before sending the follow-up email.",
        )

    verified_recipient = (app_doc.get("verified_recipient_email") or "").strip()
    to_email = (payload.to or verified_recipient).strip()
    if not to_email or "@" not in to_email:
        raise HTTPException(
            status_code=400,
            detail="A verified recipient email address is required. Add or verify the employer's official email.",
        )
    if to_email.lower().endswith(("@company.com", "@example.com", "@yourdomain.com")):
        raise HTTPException(
            status_code=400,
            detail="Placeholder recipient email addresses are blocked for safety.",
        )

    profile = db.profiles.find_one({"user_id": current_user["id"]})
    resume_doc = get_latest_user_resume(db, current_user["id"])
    draft = build_email_draft(current_user.get("name", ""), profile, job_doc, app_doc, resume_doc)
    subject = (payload.subject or app_doc.get("email_subject") or draft["subject"]).strip()
    body_text = (payload.body or app_doc.get("email_body") or draft["body"]).strip()

    try:
        sent = send_authorized_gmail(
            db=db,
            user_id=current_user["id"],
            to_email=to_email,
            subject=subject,
            body_text=body_text,
            resume_doc=resume_doc,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        db.applications.update_one(
            {"_id": app_oid},
            {"$set": {"email_status": "failed", "last_error": f"Gmail send failed: {exc.__class__.__name__}"}},
        )
        raise HTTPException(status_code=502, detail=f"Gmail send failed: {exc.__class__.__name__}") from exc

    now = utc_now()
    db.applications.update_one(
        {"_id": app_oid},
        {
            "$set": {
                "status": "Submitted",
                "email_status": "sent",
                "email_sent_at": now,
                "submission_channel": "email" if method == "EMAIL" else "form_then_email",
                "submission_verified": True,
                "confirmation_message_id": sent["message_id"],
                "submitted_at": now,
                "updated_at": now,
            }
        },
    )
    record_event(
        db,
        application_id=application_id,
        user_id=current_user["id"],
        event_type="email_sent_verified",
        message=f"Email sent via authorized Gmail to {sent['recipient']}.",
        metadata={"message_id": sent["message_id"], "thread_id": sent.get("thread_id")},
    )
    return success_response(
        message="Application email sent and verified via Gmail.",
        data=sent,
    )
