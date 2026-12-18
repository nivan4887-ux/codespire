"""Standalone background runner: APScheduler discovery + MongoDB execution queue worker.

Run separately from Uvicorn so scheduled tasks never duplicate across reload/workers:
    python -m app.worker.runner
"""

from __future__ import annotations

import logging
import time
from typing import Any

from app.config import get_settings
from app.database import db_manager
from app.services.execution_service import (
    claim_next_execution_job,
    finalize_execution_result,
    record_event,
)
from app.services.gmail_service import build_email_draft, send_authorized_gmail
from app.services.job_service import sync_jobs
from app.services.resume_service import get_latest_user_resume
from app.utils.security import parse_object_id
from app.worker.browser_worker import execute_playwright_application

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


def process_one_execution_job(db: Any, exec_job: dict[str, Any]) -> dict[str, Any]:
    """Process a single claimed execution_jobs document."""
    user_id = exec_job["user_id"]
    app_id = exec_job["application_id"]
    job_id = exec_job["job_id"]
    task_type = exec_job.get("task_type", "playwright_submit")
    user_answers = (exec_job.get("payload") or {}).get("user_answers") or {}

    record_event(db, app_id, user_id, "started", f"Worker started {task_type} task.")

    user = db.users.find_one({"_id": parse_object_id(user_id, "user_id")})
    profile = db.profiles.find_one({"user_id": user_id})
    resume_doc = get_latest_user_resume(db, user_id)
    job = db.jobs.find_one({"_id": parse_object_id(job_id, "job_id")})
    app_doc = db.applications.find_one({"_id": parse_object_id(app_id, "application_id")})

    if not user or not job or not app_doc:
        return finalize_execution_result(
            db, exec_job, "failed", "Required user, job, or application record no longer exists."
        )

    if job.get("is_demo"):
        return finalize_execution_result(
            db, exec_job, "failed", "[DEMO] listings cannot be submitted automatically."
        )

    if task_type == "gmail_send":
        draft = build_email_draft(user.get("name", ""), profile, job, app_doc, resume_doc)
        if not draft["to"]:
            return finalize_execution_result(
                db,
                exec_job,
                "needs_user_action",
                "No recipient application email was detected for this job.",
            )
        try:
            sent = send_authorized_gmail(
                db=db,
                user_id=user_id,
                to_email=draft["to"],
                subject=draft["subject"],
                body_text=draft["body"],
                resume_doc=resume_doc,
            )
            return finalize_execution_result(
                db,
                exec_job,
                "submitted",
                f"Application email sent via authorized Gmail to {sent['recipient']}.",
                confirmation_message_id=sent["message_id"],
                metadata={"thread_id": sent.get("thread_id"), "sender": sent.get("sender")},
            )
        except Exception as exc:
            return finalize_execution_result(
                db,
                exec_job,
                "needs_user_action",
                f"Email sending paused: {exc}",
            )

    # Default: Playwright ATS form worker
    result = execute_playwright_application(
        user={
            "id": str(user["_id"]),
            "name": user.get("name", ""),
            "email": user.get("email", ""),
        },
        profile=profile,
        resume_doc=resume_doc,
        job=job,
        application=app_doc,
        user_answers=user_answers,
    )
    return finalize_execution_result(
        db,
        exec_job,
        result["outcome"],
        result["message"],
        confirmation_reference=result.get("confirmation_reference"),
        confirmation_url=result.get("confirmation_url"),
        pending_questions=result.get("pending_questions"),
    )


def run_worker_forever() -> None:
    """Run optional APScheduler sync loop + execution queue poller."""
    settings = get_settings()
    db = db_manager.get_db()
    scheduler = None

    if settings.enable_scheduler:
        from apscheduler.schedulers.background import BackgroundScheduler

        scheduler = BackgroundScheduler()
        scheduler.add_job(
            lambda: sync_jobs(db, trigger="scheduled"),
            "interval",
            minutes=settings.job_sync_interval_minutes,
            id="applyflow_scheduled_sync",
            replace_existing=True,
        )
        scheduler.start()
        logger.info("Scheduled job discovery active every %d min.", settings.job_sync_interval_minutes)

    logger.info("ApplyFlow worker loop started (automation_enabled=%s).", settings.automation_worker_enabled)
    try:
        while True:
            if settings.automation_worker_enabled:
                task = claim_next_execution_job(db)
                if task:
                    logger.info("Processing task %s (%s)", task["_id"], task.get("task_type"))
                    try:
                        process_one_execution_job(db, task)
                    except Exception as exc:
                        logger.exception("Unhandled error processing execution job %s", task.get("_id"))
                        try:
                            finalize_execution_result(
                                db,
                                task,
                                "failed",
                                f"Unexpected worker error ({exc.__class__.__name__}). Check worker logs.",
                            )
                        except Exception:
                            logger.exception("Failed to record failure state for task %s", task.get("_id"))
                    continue
            time.sleep(3.0)
    except KeyboardInterrupt:
        logger.info("Worker shutting down...")
    finally:
        if scheduler:
            scheduler.shutdown(wait=False)
        db_manager.close()


if __name__ == "__main__":
    run_worker_forever()
