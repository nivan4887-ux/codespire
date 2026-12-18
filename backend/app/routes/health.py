"""Health check and root endpoints."""

from __future__ import annotations

from fastapi import APIRouter

from app.config import get_settings
from app.database import db_manager
from app.dependencies import success_response

router = APIRouter(tags=["Health"])


@router.get("/", summary="API root welcome endpoint")
def root() -> dict:
    settings = get_settings()
    return success_response(
        message="ApplyFlow API is running",
        data={
            "name": settings.app_name,
            "tagline": settings.app_tagline,
            "version": settings.app_version,
            "docs_url": "/docs",
        },
    )


@router.get("/health", summary="Backend and database health check")
def health_check() -> dict:
    settings = get_settings()
    db_connected, db_detail = db_manager.check_connection()
    return success_response(
        message="Health check completed",
        data={
            "status": "ok",
            "version": settings.app_version,
            "database": {
                "connected": db_connected,
                "status": db_detail,
                "database_name": settings.database_name,
            },
            "ai_matching": {
                "gemini_configured": settings.gemini_enabled,
                "mode": "gemini+deterministic" if settings.gemini_enabled else "deterministic_fallback",
            },
            "job_discovery": {
                "greenhouse_boards_configured": len(settings.greenhouse_boards),
                "demo_fallback_enabled": True,
            },
        },
    )
