"""Resume Pydantic schemas."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class ResumeResponse(BaseModel):
    id: str
    user_id: str
    filename: str
    content_type: str = ""
    file_size_bytes: int = 0
    extracted_text: str
    extracted_text_preview: str = ""
    skills_extracted: list[str] = Field(default_factory=list)
    skill_extraction_mode: str = "keyword"
    uploaded_at: datetime
