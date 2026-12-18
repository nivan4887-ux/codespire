"""Job listing and match Pydantic schemas."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class JobResponse(BaseModel):
    id: str
    external_job_id: str
    title: str
    company: str
    location: str
    description: str
    requirements: list[str] = Field(default_factory=list)
    employment_type: str
    source: str
    ats_type: str = "none"
    application_channel: str = "demo"
    application_email: str | None = None
    job_url: str
    is_demo: bool = False
    is_active: bool = True
    first_seen_at: datetime | None = None
    last_seen_at: datetime | None = None
    posted_at: datetime | None = None


class JobSyncRequest(BaseModel):
    boards: list[str] | None = Field(
        default=None,
        description="Optional Greenhouse board tokens to override configured sources for this sync.",
        examples=[["stripe"]],
    )
    lever_boards: list[str] | None = Field(
        default=None,
        description="Optional Lever company slugs to override configured sources for this sync.",
    )
    include_demo_fallback: bool = Field(
        default=True,
        description="Seed clearly labeled demo jobs when no external board is configured or all fail.",
    )


class JobMatchResponse(BaseModel):
    id: str
    user_id: str
    job_id: str
    job: JobResponse
    match_score: float = Field(..., ge=0.0, le=100.0)
    matched_skills: list[str] = Field(default_factory=list)
    missing_skills: list[str] = Field(default_factory=list)
    experience_compatibility: str
    explanation: str
    eligibility_warnings: list[str] = Field(default_factory=list)
    hard_eligibility_passed: bool = True
    disqualifiers: list[str] = Field(default_factory=list)
    priority_score: float = 0.0
    priority_tier: str = "Good Match"
    score_breakdown: dict[str, float] = Field(default_factory=dict)
    matching_mode: str = "deterministic"
    created_at: datetime
