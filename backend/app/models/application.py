"""Application preparation and tracking Pydantic schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

ApplicationStatus = Literal[
    "Discovered",
    "Recommended",
    "Approved",
    "Preparing",
    "Prepared",
    "Ready for Automation",
    "Ready for Review",
    "Running",
    "Needs User Action",
    "Submitted",
    "Interview",
    "Rejected",
    "Withdrawn",
    "Failed",
]

ALLOWED_APPLICATION_STATUSES: tuple[str, ...] = (
    "Discovered",
    "Recommended",
    "Approved",
    "Preparing",
    "Prepared",
    "Ready for Automation",
    "Ready for Review",
    "Running",
    "Needs User Action",
    "Submitted",
    "Interview",
    "Rejected",
    "Withdrawn",
    "Failed",
)


class ApplicationStatusUpdateRequest(BaseModel):
    status: ApplicationStatus = Field(..., examples=["Ready for Review"])


class ApplicationResumeRequest(BaseModel):
    answers: dict[str, str] = Field(
        default_factory=dict,
        description="Answers supplied by the candidate for paused/missing questions.",
    )


class EmailSendRequest(BaseModel):
    to: str | None = Field(default=None, description="Optional override recipient email.")
    subject: str | None = Field(default=None, description="Optional edited email subject.")
    body: str | None = Field(default=None, description="Optional edited email body.")
    authorized: bool = Field(
        default=False,
        description="Explicit user authorization required before sending any email.",
    )


class ApplicationResponse(BaseModel):
    id: str
    user_id: str
    job_id: str
    status: ApplicationStatus
    tailored_resume: str
    cover_letter: str
    generation_mode: str = "template"
    submission_channel: str = "manual"
    submission_verified: bool = False
    confirmation_reference: str | None = None
    confirmation_url: str | None = None
    confirmation_message_id: str | None = None
    submitted_at: datetime | None = None
    pending_questions: list[dict[str, Any]] = Field(default_factory=list)
    last_error: str | None = None
    job: dict[str, Any] | None = None
    created_at: datetime
    updated_at: datetime
