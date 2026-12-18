"""ApplyFlow FastAPI application entrypoint."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.database import db_manager
from app.dependencies import error_response
from app.routes import (
    applications,
    approvals,
    auth,
    health,
    integrations,
    jobs,
    notifications,
    profile,
    resume,
    sources,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize MongoClient lazily without making external API calls at startup."""
    settings = get_settings()
    if settings.mongodb_uri:
        db_manager.connect()
        logger.info("MongoDB client initialized for database '%s'", settings.database_name)
    else:
        logger.warning("Starting without MONGODB_URI configured. Set it in backend/.env.")
    yield
    db_manager.close()


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title=settings.app_name,
        description=(
            f"{settings.app_tagline}\n\n"
            "Phase 1 backend API for ApplyFlow: authentication, profile management, "
            "PDF/DOCX resume parsing, job discovery (Greenhouse public boards with demo fallback), "
            "AI/deterministic weighted job matching, job approval workflow, and ethical application preparation."
        ),
        version=settings.app_version,
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(HTTPException)
    async def http_exception_handler(_request: Request, exc: HTTPException) -> JSONResponse:
        detail = exc.detail if isinstance(exc.detail, str) else str(exc.detail)
        message_map = {
            400: "Bad request",
            401: "Unauthorized",
            403: "Forbidden",
            404: "Resource not found",
            409: "Conflict",
            413: "Payload too large",
            422: "Validation error",
            503: "Service unavailable",
        }
        return JSONResponse(
            status_code=exc.status_code,
            content=error_response(
                message=message_map.get(exc.status_code, "Request failed"),
                detail=detail,
            ),
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = exc.errors()
        summary_parts = []
        for err in errors[:5]:
            loc = ".".join(str(part) for part in err.get("loc", []) if part != "body")
            msg = err.get("msg", "Invalid value")
            summary_parts.append(f"{loc}: {msg}" if loc else msg)
        detail = "; ".join(summary_parts) or "Invalid request payload."
        return JSONResponse(
            status_code=422,
            content=error_response(message="Validation error", detail=detail),
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled server error: %s", exc)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=error_response(
                message="Something went wrong",
                detail="An unexpected internal server error occurred.",
            ),
        )

    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(profile.router)
    app.include_router(resume.router)
    app.include_router(jobs.router)
    app.include_router(approvals.router)
    app.include_router(applications.router)
    app.include_router(sources.router)
    app.include_router(notifications.router)
    app.include_router(integrations.router)

    return app


app = create_app()
