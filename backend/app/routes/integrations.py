"""Authorized Gmail OAuth 2.0 integration endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from fastapi.responses import RedirectResponse
from pymongo.database import Database

from app.config import get_settings
from app.database import get_database
from app.dependencies import get_current_user, success_response
from app.services.gmail_service import (
    build_gmail_auth_url,
    complete_gmail_oauth,
    disconnect_gmail,
    get_gmail_status,
)

router = APIRouter(prefix="/integrations/gmail", tags=["Integrations"])


@router.get("/connect", summary="Generate Google OAuth authorization URL for Gmail sending")
def gmail_connect_endpoint(
    current_user: dict = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> dict:
    data = build_gmail_auth_url(db, user_id=current_user["id"])
    return success_response(message="Gmail authorization URL generated", data=data)


@router.get("/callback", summary="Google OAuth callback handler")
def gmail_callback_endpoint(
    code: str = Query(...),
    state: str = Query(...),
    db: Database = Depends(get_database),
):
    complete_gmail_oauth(db, code=code, state=state)
    settings = get_settings()
    redirect_target = f"{settings.cors_origins[0]}/settings?gmail=connected"
    return RedirectResponse(url=redirect_target)


@router.get("/status", summary="Check Gmail OAuth connection status (never returns tokens)")
def gmail_status_endpoint(
    current_user: dict = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> dict:
    data = get_gmail_status(db, user_id=current_user["id"])
    return success_response(message="Gmail integration status retrieved", data=data)


@router.post("/disconnect", summary="Disconnect Gmail OAuth and delete stored tokens")
def gmail_disconnect_endpoint(
    current_user: dict = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> dict:
    data = disconnect_gmail(db, user_id=current_user["id"])
    return success_response(message="Gmail account disconnected", data=data)
