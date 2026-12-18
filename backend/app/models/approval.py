"""Job approval Pydantic schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


class ApprovalRequest(BaseModel):
    status: Literal["approved", "rejected"] = Field(..., examples=["approved"])
    auto_prepare: bool = Field(
        default=True,
        description="Automatically prepare tailored materials (and safely queue automation when eligible & authorized) on approval.",
    )
    authorize_auto_apply: bool | None = Field(
        default=None,
        description="Optional per-job override authorizing Playwright execution when all safety checks pass.",
    )

    @field_validator("status", mode="before")
    @classmethod
    def normalize_status(cls, value: str) -> str:
        if isinstance(value, str):
            return value.strip().lower()
        return value


class ApprovalResponse(BaseModel):
    id: str
    user_id: str
    job_id: str
    status: Literal["approved", "rejected"]
    job: dict[str, Any] | None = None
    application: dict[str, Any] | None = None
    workflow: dict[str, Any] | None = None
    created_at: datetime
    updated_at: datetime
