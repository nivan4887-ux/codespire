"""Resume upload, retrieval, and deletion endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, UploadFile, status
from pymongo.database import Database

from app.config import get_settings
from app.database import get_database
from app.dependencies import get_current_user, success_response
from app.services.resume_service import (
    delete_user_resume,
    get_latest_user_resume,
    list_user_resumes,
    upload_resume,
)
from app.utils.resume_profile_extractor import extract_profile_from_resume

router = APIRouter(prefix="/resume", tags=["Resume"])


@router.post("/upload", status_code=status.HTTP_201_CREATED, summary="Upload and parse a PDF or DOCX resume")
async def upload_resume_endpoint(
    file: UploadFile = File(..., description="PDF or DOCX resume file (max 5 MB)"),
    current_user: dict = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> dict:
    settings = get_settings()
    # Read up to max_size + 1 bytes to reject oversized files without buffering huge payloads.
    file_bytes = await file.read(settings.max_upload_size_bytes + 1)
    data = upload_resume(
        db=db,
        user_id=current_user["id"],
        filename=file.filename or "resume",
        content_type=file.content_type,
        file_bytes=file_bytes,
    )
    # Attach read-only extracted profile preview (NEVER overwrites saved profile data!)
    data["extracted_profile"] = extract_profile_from_resume(
        data.get("extracted_text", ""),
        account_email=current_user.get("email", ""),
    )
    return success_response(message="Resume uploaded and processed successfully", data=data)


@router.post("/extract-profile", summary="Extract structured profile preview from latest uploaded resume")
def extract_profile_endpoint(
    current_user: dict = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> dict:
    latest = get_latest_user_resume(db, current_user["id"])
    if not latest:
        from fastapi import HTTPException
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No uploaded resume found. Upload a PDF or DOCX resume first.",
        )
    preview = extract_profile_from_resume(
        str(latest.get("extracted_text") or ""),
        account_email=current_user.get("email", ""),
    )
    return success_response(message="Profile preview extracted (not saved)", data=preview)


@router.get("", summary="List authenticated user's uploaded resumes")
def list_resumes_endpoint(
    current_user: dict = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> dict:
    resumes = list_user_resumes(db=db, user_id=current_user["id"])
    return success_response(message="Resumes retrieved successfully", data=resumes)


@router.delete("/{resume_id}", summary="Delete a resume belonging to the authenticated user")
def delete_resume_endpoint(
    resume_id: str,
    current_user: dict = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> dict:
    deleted = delete_user_resume(db=db, user_id=current_user["id"], resume_id=resume_id)
    return success_response(message="Resume deleted successfully", data=deleted)
