"""User profile Pydantic schemas."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


def _clean_string_list(values: list[str] | None) -> list[str]:
    if not values:
        return []
    seen: set[str] = set()
    cleaned: list[str] = []
    for item in values:
        text = str(item).strip()
        key = text.lower()
        if text and key not in seen:
            seen.add(key)
            cleaned.append(text)
    return cleaned


class ProfileBase(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    full_name: str = Field(..., min_length=2, max_length=120, examples=["Alex Morgan"])
    education: str = Field(default="", max_length=200, examples=["Undergraduate"])
    degree: str = Field(default="", max_length=200, examples=["B.S. Computer Science"])
    university: str = Field(default="", max_length=200, examples=["State University"])
    graduation_year: int | None = Field(default=None, ge=1950, le=2035, examples=[2024])
    skills: list[str] = Field(default_factory=list, examples=[["Python", "FastAPI", "MongoDB", "React"]])
    experience_years: float = Field(default=0.0, ge=0.0, le=60.0, examples=[2.5])
    experience_description: str = Field(
        default="",
        max_length=5000,
        examples=["Built REST APIs with FastAPI and MongoDB for an internal analytics tool."],
    )
    preferred_roles: list[str] = Field(
        default_factory=list,
        examples=[["Backend Engineer", "Python Developer"]],
    )
    preferred_locations: list[str] = Field(
        default_factory=list,
        examples=[["Remote", "Bengaluru", "San Francisco"]],
    )
    preferred_salary: str = Field(default="", max_length=100, examples=["$90,000 - $120,000"])
    employment_type: str = Field(default="Full-time", max_length=60, examples=["Full-time"])
    contact_details: dict | None = Field(default=None)
    eligibility_answers: dict | None = Field(default=None)
    automation_preferences: dict | None = Field(default=None)
    onboarding_completed: bool | None = Field(default=None)

    @field_validator("skills", "preferred_roles", "preferred_locations", mode="before")
    @classmethod
    def normalize_lists(cls, value: list[str] | str | None) -> list[str]:
        if isinstance(value, str):
            return _clean_string_list(value.split(","))
        return _clean_string_list(value)


class ProfileCreateRequest(ProfileBase):
    pass


class ProfileUpdateRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    education: str | None = Field(default=None, max_length=200)
    degree: str | None = Field(default=None, max_length=200)
    university: str | None = Field(default=None, max_length=200)
    graduation_year: int | None = Field(default=None, ge=1950, le=2035)
    skills: list[str] | None = None
    experience_years: float | None = Field(default=None, ge=0.0, le=60.0)
    experience_description: str | None = Field(default=None, max_length=5000)
    preferred_roles: list[str] | None = None
    preferred_locations: list[str] | None = None
    preferred_salary: str | None = Field(default=None, max_length=100)
    employment_type: str | None = Field(default=None, max_length=60)
    contact_details: dict | None = None
    eligibility_answers: dict | None = None
    automation_preferences: dict | None = None
    onboarding_completed: bool | None = None

    @field_validator("skills", "preferred_roles", "preferred_locations", mode="before")
    @classmethod
    def normalize_optional_lists(cls, value: list[str] | str | None) -> list[str] | None:
        if value is None:
            return None
        if isinstance(value, str):
            return _clean_string_list(value.split(","))
        return _clean_string_list(value)


class ProfileResponse(ProfileBase):
    user_id: str
    updated_at: datetime
