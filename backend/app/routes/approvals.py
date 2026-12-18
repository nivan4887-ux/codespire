"""Job approval and rejection endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status
from pymongo.database import Database

from app.database import get_database
from app.dependencies import get_current_user, success_response
from app.models.approval import ApprovalRequest
from app.services.approval_service import list_user_approvals, record_approval

router = APIRouter(prefix="/approvals", tags=["Approvals"])


@router.post("/{job_id}", status_code=status.HTTP_201_CREATED, summary="Approve or reject a job listing")
def record_approval_endpoint(
    job_id: str,
    payload: ApprovalRequest,
    current_user: dict = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> dict:
    approval = record_approval(
        db=db,
        user_id=current_user["id"],
        job_id=job_id,
        decision=payload.status,
        user=current_user,
        auto_prepare=payload.auto_prepare,
        authorize_auto_apply=payload.authorize_auto_apply,
    )
    if payload.status == "approved" and approval.get("workflow"):
        msg = f"Job approved — {approval['workflow']['reason']}"
    else:
        msg = f"Job {payload.status} successfully."
    return success_response(message=msg, data=approval)


@router.get("", summary="List authenticated user's approval history")
def list_approvals_endpoint(
    decision: str | None = Query(default=None, alias="status", description="Filter by approved or rejected"),
    current_user: dict = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> dict:
    approvals = list_user_approvals(
        db=db,
        user_id=current_user["id"],
        decision_filter=decision,
    )
    return success_response(
        message="Approvals retrieved successfully",
        data={"items": approvals, "total": len(approvals)},
    )
