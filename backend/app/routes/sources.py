"""Job sources management and sync run observability endpoints."""

from __future__ import annotations

import re
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from pymongo import DESCENDING
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from app.database import get_database
from app.dependencies import get_current_user, success_response
from app.utils.security import parse_object_id, utc_now

router = APIRouter(prefix="/sources", tags=["Job Sources"])


class SourceCreateRequest(BaseModel):
    source_type: Literal["greenhouse", "lever"]
    identifier: str = Field(..., min_length=1, max_length=100, examples=["stripe"])
    company_name: str = Field(default="", max_length=120)
    enabled: bool = True
    poll_interval_minutes: int = Field(default=60, ge=5, le=1440)


class SourceUpdateRequest(BaseModel):
    enabled: bool | None = None
    poll_interval_minutes: int | None = Field(default=None, ge=5, le=1440)


def _serialize_source(doc: dict) -> dict:
    return {
        "id": str(doc["_id"]),
        "source_type": doc["source_type"],
        "identifier": doc["identifier"],
        "company_name": doc.get("company_name") or doc["identifier"].replace("-", " ").title(),
        "enabled": bool(doc.get("enabled", True)),
        "poll_interval_minutes": doc.get("poll_interval_minutes", 60),
        "last_polled_at": doc.get("last_polled_at"),
        "last_status": doc.get("last_status", "never"),
        "consecutive_failures": doc.get("consecutive_failures", 0),
        "created_at": doc.get("created_at"),
    }


@router.get("", summary="List configured job discovery sources")
def list_sources_endpoint(
    current_user: dict = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> dict:
    del current_user
    docs = list(db.job_sources.find({}).sort("created_at", DESCENDING))
    return success_response(
        message="Job sources retrieved successfully",
        data={"items": [_serialize_source(d) for d in docs], "total": len(docs)},
    )


@router.post("", status_code=status.HTTP_201_CREATED, summary="Add a Greenhouse or Lever job source")
def create_source_endpoint(
    payload: SourceCreateRequest,
    current_user: dict = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> dict:
    del current_user
    safe_id = re.sub(r"[^a-zA-Z0-9_\-]", "", payload.identifier.strip()).lower()
    if not safe_id:
        raise HTTPException(status_code=400, detail="Invalid board identifier.")

    doc = {
        "source_type": payload.source_type,
        "identifier": safe_id,
        "company_name": payload.company_name.strip() or safe_id.replace("-", " ").title(),
        "enabled": payload.enabled,
        "poll_interval_minutes": payload.poll_interval_minutes,
        "last_polled_at": None,
        "last_status": "never",
        "consecutive_failures": 0,
        "created_at": utc_now(),
    }
    try:
        res = db.job_sources.insert_one(doc)
    except DuplicateKeyError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Source '{payload.source_type}:{safe_id}' is already configured.",
        ) from exc
    doc["_id"] = res.inserted_id
    return success_response(message="Job source added successfully", data=_serialize_source(doc))


@router.patch("/{source_id}", summary="Enable/disable or update a job source")
def update_source_endpoint(
    source_id: str,
    payload: SourceUpdateRequest,
    current_user: dict = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> dict:
    del current_user
    oid = parse_object_id(source_id, "source_id")
    existing = db.job_sources.find_one({"_id": oid})
    if not existing:
        raise HTTPException(status_code=404, detail="Job source not found.")
    updates = payload.model_dump(exclude_unset=True)
    if updates:
        db.job_sources.update_one({"_id": oid}, {"$set": updates})
    updated = db.job_sources.find_one({"_id": oid})
    return success_response(message="Job source updated", data=_serialize_source(updated))
