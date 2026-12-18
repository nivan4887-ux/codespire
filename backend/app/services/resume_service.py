"""Resume upload, parsing, storage, retrieval, and deletion service."""

from __future__ import annotations

import logging
import uuid
from pathlib import Path
from typing import Any

from fastapi import HTTPException, status
from pymongo import DESCENDING
from pymongo.database import Database

from app.config import get_settings
from app.services.ai_service import extract_skills_with_ai
from app.utils.file_parser import (
    extract_resume_text,
    extract_skills_from_text,
    validate_resume_file,
)
from app.utils.security import parse_object_id, utc_now

logger = logging.getLogger(__name__)


def _compute_extraction_warnings(text: str, skills: list[str]) -> list[str]:
    warnings: list[str] = []
    if len(text.strip()) < 150:
        warnings.append(
            "Extracted resume text is very short. If this is a scanned/image PDF, upload a text-based PDF or DOCX."
        )
    if len(skills) < 2:
        warnings.append(
            "Few skills were automatically detected. Review and add your technical skills in your Profile."
        )
    return warnings


def _serialize_resume(doc: dict[str, Any]) -> dict[str, Any]:
    """Serialize resume document WITHOUT exposing local file paths."""
    text = str(doc.get("extracted_text") or "")
    skills = doc.get("skills_extracted", [])
    preview = text[:300] + ("..." if len(text) > 300 else "")
    return {
        "id": str(doc["_id"]),
        "user_id": doc["user_id"],
        "filename": doc["filename"],
        "content_type": doc.get("content_type", ""),
        "file_size_bytes": doc.get("file_size_bytes", 0),
        "extracted_text": text,
        "extracted_text_preview": preview,
        "skills_extracted": skills,
        "skill_extraction_mode": doc.get("skill_extraction_mode", "keyword"),
        "extraction_warnings": _compute_extraction_warnings(text, skills),
        "uploaded_at": doc["uploaded_at"],
    }


def upload_resume(
    db: Database,
    user_id: str,
    filename: str,
    content_type: str | None,
    file_bytes: bytes,
) -> dict[str, Any]:
    """Validate, parse, store file privately, and save resume metadata in MongoDB."""
    settings = get_settings()
    safe_name, ext = validate_resume_file(
        filename=filename,
        content_type=content_type,
        file_bytes=file_bytes,
        max_size_bytes=settings.max_upload_size_bytes,
    )

    extracted_text = extract_resume_text(file_bytes, ext)
    baseline_skills = extract_skills_from_text(extracted_text)
    skills, extraction_mode = extract_skills_with_ai(extracted_text, baseline_skills)

    # Store with an opaque UUID filename inside uploads/ so paths can never collide or traverse.
    stored_filename = f"{uuid.uuid4().hex}{ext}"
    target_path = settings.uploads_dir / stored_filename
    try:
        target_path.write_bytes(file_bytes)
    except OSError as exc:
        logger.warning("Could not persist uploaded file bytes to disk: %s", exc)
        stored_filename = ""

    doc = {
        "user_id": user_id,
        "filename": safe_name,
        "stored_filename": stored_filename,  # internal only, never returned in API
        "content_type": (content_type or "").split(";", 1)[0].strip().lower(),
        "file_size_bytes": len(file_bytes),
        "extracted_text": extracted_text,
        "skills_extracted": skills,
        "skill_extraction_mode": extraction_mode,
        "uploaded_at": utc_now(),
    }

    result = db.resumes.insert_one(doc)
    doc["_id"] = result.inserted_id
    return _serialize_resume(doc)


def list_user_resumes(db: Database, user_id: str) -> list[dict[str, Any]]:
    """Return all resumes belonging to the authenticated user, newest first."""
    cursor = db.resumes.find({"user_id": user_id}).sort("uploaded_at", DESCENDING)
    return [_serialize_resume(doc) for doc in cursor]


def get_latest_user_resume(db: Database, user_id: str) -> dict[str, Any] | None:
    """Return raw latest resume doc for internal matching/preparation services."""
    cursor = db.resumes.find({"user_id": user_id}).sort("uploaded_at", DESCENDING).limit(1)
    docs = list(cursor)
    return docs[0] if docs else None


def delete_user_resume(db: Database, user_id: str, resume_id: str) -> dict[str, Any]:
    """Delete a resume only if it belongs to the authenticated user."""
    resume_oid = parse_object_id(resume_id, field_name="resume_id")
    existing = db.resumes.find_one({"_id": resume_oid, "user_id": user_id})
    if not existing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Resume not found.",
        )

    db.resumes.delete_one({"_id": resume_oid, "user_id": user_id})

    stored_filename = existing.get("stored_filename")
    if stored_filename:
        settings = get_settings()
        candidate = (settings.uploads_dir / Path(stored_filename).name).resolve()
        if settings.uploads_dir.resolve() in candidate.parents and candidate.exists():
            try:
                candidate.unlink()
            except OSError:
                pass

    return {"deleted_id": str(resume_oid), "filename": existing.get("filename", "")}
