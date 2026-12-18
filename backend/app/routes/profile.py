"""User profile endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from pymongo.database import Database

from app.database import get_database
from app.dependencies import get_current_user, success_response
from app.models.profile import ProfileCreateRequest, ProfileUpdateRequest
from app.utils.security import utc_now

router = APIRouter(prefix="/profile", tags=["Profile"])


def _compute_profile_warnings(doc: dict) -> list[str]:
    warnings: list[str] = []
    full_name = str(doc.get("full_name") or "").strip()
    if len(full_name.split()) < 2:
        warnings.append("Add your full first and last name for professional cover letters.")
    if not (doc.get("skills") or []):
        warnings.append("Add technical skills to improve job matching accuracy.")
    if not str(doc.get("experience_description") or "").strip():
        warnings.append("Add an experience summary to strengthen tailored application materials.")
    if not (doc.get("preferred_roles") or []):
        warnings.append("Add preferred job roles so ApplyFlow can prioritize matching categories.")
    contact = doc.get("contact_details") or {}
    if not str(contact.get("phone") or "").strip():
        warnings.append("Add a phone number in contact details for automated ATS form pre-flight.")
    return warnings


def _serialize_profile(doc: dict) -> dict:
    return {
        "user_id": doc["user_id"],
        "full_name": doc.get("full_name", ""),
        "education": doc.get("education", ""),
        "degree": doc.get("degree", ""),
        "university": doc.get("university", ""),
        "graduation_year": doc.get("graduation_year"),
        "skills": doc.get("skills", []),
        "experience_years": doc.get("experience_years", 0.0),
        "experience_description": doc.get("experience_description", ""),
        "preferred_roles": doc.get("preferred_roles", []),
        "preferred_locations": doc.get("preferred_locations", []),
        "preferred_salary": doc.get("preferred_salary", ""),
        "employment_type": doc.get("employment_type", "Full-time"),
        "contact_details": doc.get("contact_details") or {},
        "eligibility_answers": doc.get("eligibility_answers") or {},
        "automation_preferences": doc.get("automation_preferences") or {
            "auto_prepare_on_approve": True,
            "auto_execute_on_approve": False,
            "min_match_score_to_notify": 70.0,
        },
        "profile_warnings": _compute_profile_warnings(doc),
        # Existing profiles created before resume-first onboarding default to True so users are never forced to repeat onboarding.
        "onboarding_completed": bool(doc.get("onboarding_completed", True)),
        "updated_at": doc["updated_at"],
    }


@router.get("", summary="Retrieve authenticated user's profile")
def get_profile(
    current_user: dict = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> dict:
    profile = db.profiles.find_one({"user_id": current_user["id"]})
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Profile not found. Create one using POST /profile.",
        )
    return success_response(
        message="Profile retrieved successfully",
        data=_serialize_profile(profile),
    )


@router.post("", status_code=status.HTTP_201_CREATED, summary="Create user profile")
def create_profile(
    payload: ProfileCreateRequest,
    current_user: dict = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> dict:
    existing = db.profiles.find_one({"user_id": current_user["id"]})
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Profile already exists. Use PUT /profile to update it.",
        )

    doc = payload.model_dump()
    doc["user_id"] = current_user["id"]
    doc["updated_at"] = utc_now()
    db.profiles.insert_one(doc)
    return success_response(
        message="Profile created successfully",
        data=_serialize_profile(doc),
    )


@router.put("", summary="Update user profile")
def update_profile(
    payload: ProfileUpdateRequest,
    current_user: dict = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> dict:
    existing = db.profiles.find_one({"user_id": current_user["id"]})
    if not existing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Profile not found. Create one using POST /profile first.",
        )

    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        return success_response(
            message="No changes provided; existing profile returned",
            data=_serialize_profile(existing),
        )

    updates["updated_at"] = utc_now()
    db.profiles.update_one({"user_id": current_user["id"]}, {"$set": updates})
    updated = db.profiles.find_one({"user_id": current_user["id"]})
    return success_response(
        message="Profile updated successfully",
        data=_serialize_profile(updated),
    )
