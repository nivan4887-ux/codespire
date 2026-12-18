"""In-app notification endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from pymongo.database import Database

from app.database import get_database
from app.dependencies import get_current_user, success_response
from app.services.notification_service import (
    list_notifications,
    mark_all_notifications_read,
    mark_notification_read,
)

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get("", summary="List authenticated user's notifications")
def list_notifications_endpoint(
    unread_only: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=200),
    current_user: dict = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> dict:
    data = list_notifications(db, user_id=current_user["id"], unread_only=unread_only, limit=limit)
    return success_response(message="Notifications retrieved successfully", data=data)


@router.patch("/{notification_id}/read", summary="Mark a notification as read")
def mark_read_endpoint(
    notification_id: str,
    current_user: dict = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> dict:
    data = mark_notification_read(db, user_id=current_user["id"], notification_id=notification_id)
    return success_response(message="Notification marked as read", data=data)


@router.post("/read-all", summary="Mark all notifications as read")
def mark_all_read_endpoint(
    current_user: dict = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> dict:
    count = mark_all_notifications_read(db, user_id=current_user["id"])
    return success_response(
        message="All notifications marked as read",
        data={"updated_count": count},
    )
