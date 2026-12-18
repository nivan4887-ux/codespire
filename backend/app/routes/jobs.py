"""Job discovery, sync, and AI matching endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Body, Depends, Query
from pymongo.database import Database

from app.database import get_database
from app.dependencies import get_current_user, success_response
from app.models.job import JobSyncRequest
from app.services.job_service import get_job_by_id, get_last_sync_info, list_jobs, sync_jobs
from app.services.matching_service import get_matched_jobs_for_user

router = APIRouter(prefix="/jobs", tags=["Jobs & Matching"])


@router.get("", summary="Search and filter discovered jobs")
def get_jobs_endpoint(
    role: str | None = Query(default=None, description="Keyword search across title, company, and description"),
    location: str | None = Query(default=None, description="Filter by location substring (e.g. Remote, Bengaluru)"),
    employment_type: str | None = Query(default=None, description="Filter by employment type (e.g. Full-time, Internship)"),
    source: str | None = Query(default=None, description="Filter by source (e.g. greenhouse, lever, demo)"),
    limit: int = Query(default=50, ge=1, le=200),
    skip: int = Query(default=0, ge=0),
    db: Database = Depends(get_database),
) -> dict:
    data = list_jobs(
        db=db,
        role=role,
        location=location,
        employment_type=employment_type,
        source=source,
        limit=limit,
        skip=skip,
    )
    return success_response(message="Jobs retrieved successfully", data=data)


@router.get("/matched", summary="Get ranked job matches with eligibility and priority tiers")
def get_matched_jobs_endpoint(
    min_score: float = Query(default=0.0, ge=0.0, le=100.0),
    priority_tier: str | None = Query(default=None, description="Filter: High Priority, Good Match, Low Match"),
    limit: int = Query(default=50, ge=1, le=200),
    use_ai: bool = Query(default=True, description="Use Gemini enhancement when GEMINI_API_KEY is configured"),
    current_user: dict = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> dict:
    matches = get_matched_jobs_for_user(
        db=db,
        user_id=current_user["id"],
        min_score=min_score,
        limit=limit,
        use_ai=use_ai,
        priority_tier=priority_tier,
    )
    return success_response(
        message="Matched job recommendations retrieved successfully",
        data={"items": matches, "total": len(matches)},
    )


@router.get("/sync/status", summary="Retrieve latest job synchronization run status")
def get_sync_status_endpoint(
    db: Database = Depends(get_database),
) -> dict:
    last_sync = get_last_sync_info(db)
    return success_response(
        message="Latest sync status retrieved",
        data={"last_sync": last_sync},
    )


@router.post("/sync", summary="Sync jobs from Greenhouse/Lever boards or seed demo listings")
def sync_jobs_endpoint(
    payload: JobSyncRequest | None = Body(default=None),
    current_user: dict = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> dict:
    del current_user
    req = payload or JobSyncRequest()
    result = sync_jobs(
        db=db,
        boards=req.boards,
        lever_boards=req.lever_boards,
        include_demo_fallback=req.include_demo_fallback,
        trigger="manual",
    )
    msg = (
        "No external jobs available; clearly labeled demo jobs synced for demonstration"
        if result["used_demo_fallback"]
        else "Jobs synced successfully from configured sources"
    )
    return success_response(message=msg, data=result)


@router.get("/{job_id}", summary="Get details for a single job listing")
def get_job_endpoint(job_id: str, db: Database = Depends(get_database)) -> dict:
    job = get_job_by_id(db=db, job_id=job_id)
    return success_response(message="Job retrieved successfully", data=job)
