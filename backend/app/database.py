"""MongoDB connection management and index initialization."""

from __future__ import annotations

import logging
from typing import Any

from pymongo import ASCENDING, DESCENDING, MongoClient
from pymongo.database import Database
from pymongo.errors import PyMongoError

from app.config import get_settings

logger = logging.getLogger(__name__)


class DatabaseManager:
    """Lazy PyMongo client manager that degrades gracefully when MongoDB is unreachable."""

    def __init__(self) -> None:
        self.client: Any = None
        self.db: Any = None
        self._indexes_initialized: bool = False

    def connect(self, uri: str | None = None, db_name: str | None = None) -> None:
        """Create MongoClient without performing blocking external network calls."""
        settings = get_settings()
        target_uri = (uri if uri is not None else settings.mongodb_uri).strip()
        target_db = (db_name if db_name is not None else settings.database_name).strip() or "applyflow"

        if not target_uri:
            logger.warning(
                "MONGODB_URI is not configured. Database-backed endpoints will return 503 until configured."
            )
            self.client = None
            self.db = None
            self._indexes_initialized = False
            return

        client_kwargs: dict[str, Any] = {
            "serverSelectionTimeoutMS": 5000,
            "connectTimeoutMS": 5000,
        }
        try:
            import certifi

            client_kwargs["tlsCAFile"] = certifi.where()
        except ImportError:  # pragma: no cover
            pass

        self.client = MongoClient(target_uri, **client_kwargs)
        self.db = self.client[target_db]
        self._indexes_initialized = False

    def set_database(self, db: Any, client: Any = None) -> None:
        """Inject a database instance (used by automated tests)."""
        self.client = client
        self.db = db
        self._indexes_initialized = False
        self.ensure_indexes()

    def close(self) -> None:
        if self.client is not None:
            try:
                self.client.close()
            except Exception:  # pragma: no cover - defensive cleanup
                pass
        self.client = None
        self.db = None
        self._indexes_initialized = False

    def get_db(self) -> Database:
        """Return the active database handle, attempting lazy initialization if needed."""
        if self.db is None:
            self.connect()
        if self.db is None:
            raise RuntimeError("Database is not configured. Set MONGODB_URI in your environment.")
        if not self._indexes_initialized:
            self.ensure_indexes()
        return self.db

    def ensure_indexes(self) -> bool:
        """Create required indexes idempotently."""
        if self.db is None:
            return False
        try:
            self.db.users.create_index([("email", ASCENDING)], unique=True, name="uniq_user_email")
            self.db.profiles.create_index([("user_id", ASCENDING)], unique=True, name="uniq_profile_user")
            self.db.resumes.create_index(
                [("user_id", ASCENDING), ("uploaded_at", DESCENDING)],
                name="idx_resume_user_uploaded",
            )
            self.db.jobs.create_index(
                [("source", ASCENDING), ("external_job_id", ASCENDING)],
                unique=True,
                name="uniq_job_source_external_id",
            )
            self.db.jobs.create_index([("title", ASCENDING)], name="idx_job_title")
            self.db.jobs.create_index([("location", ASCENDING)], name="idx_job_location")
            self.db.jobs.create_index([("employment_type", ASCENDING)], name="idx_job_employment_type")

            self.db.job_matches.create_index(
                [("user_id", ASCENDING), ("job_id", ASCENDING)],
                unique=True,
                name="uniq_match_user_job",
            )
            self.db.job_matches.create_index(
                [("user_id", ASCENDING), ("match_score", DESCENDING)],
                name="idx_match_user_score",
            )

            self.db.approvals.create_index(
                [("user_id", ASCENDING), ("job_id", ASCENDING)],
                unique=True,
                name="uniq_approval_user_job",
            )
            self.db.applications.create_index(
                [("user_id", ASCENDING), ("job_id", ASCENDING)],
                unique=True,
                name="uniq_application_user_job",
            )
            self.db.applications.create_index(
                [("user_id", ASCENDING), ("updated_at", DESCENDING)],
                name="idx_application_user_updated",
            )

            # Phase 3 additive collections & indexes
            self.db.jobs.create_index(
                [("is_active", ASCENDING), ("first_seen_at", DESCENDING)],
                name="idx_job_active_first_seen",
            )
            self.db.job_sources.create_index(
                [("source_type", ASCENDING), ("identifier", ASCENDING)],
                unique=True,
                name="uniq_job_source_type_identifier",
            )
            self.db.sync_runs.create_index(
                [("started_at", DESCENDING)],
                name="idx_sync_runs_started",
            )
            self.db.notifications.create_index(
                [("user_id", ASCENDING), ("read", ASCENDING), ("created_at", DESCENDING)],
                name="idx_notifications_user_read_created",
            )
            self.db.notifications.create_index(
                [("user_id", ASCENDING), ("dedup_key", ASCENDING)],
                unique=True,
                sparse=True,
                name="uniq_notification_user_dedup",
            )
            self.db.execution_jobs.create_index(
                [("status", ASCENDING), ("locked_until", ASCENDING), ("created_at", ASCENDING)],
                name="idx_exec_jobs_status_lock_created",
            )
            self.db.execution_jobs.create_index(
                [("application_id", ASCENDING), ("task_type", ASCENDING)],
                name="idx_exec_jobs_app_task",
            )
            self.db.execution_events.create_index(
                [("application_id", ASCENDING), ("created_at", ASCENDING)],
                name="idx_exec_events_app_created",
            )
            self.db.oauth_connections.create_index(
                [("user_id", ASCENDING), ("provider", ASCENDING)],
                unique=True,
                name="uniq_oauth_user_provider",
            )
            self._indexes_initialized = True
            return True
        except PyMongoError as exc:
            logger.warning("Could not initialize MongoDB indexes yet: %s", exc)
            return False

    def check_connection(self) -> tuple[bool, str]:
        """Ping MongoDB and return connectivity status with a human-readable detail."""
        settings = get_settings()
        if not settings.mongodb_uri and self.db is None:
            return False, "MONGODB_URI is not configured"
        if self.db is None:
            self.connect()
        if self.db is None:
            return False, "Database client not initialized"
        try:
            self.db.command("ping")
            if not self._indexes_initialized:
                self.ensure_indexes()
            return True, "connected"
        except PyMongoError as exc:
            return False, f"unavailable: {exc.__class__.__name__}"


db_manager = DatabaseManager()


def get_database() -> Database:
    """FastAPI dependency returning the MongoDB database handle."""
    from fastapi import HTTPException, status

    try:
        return db_manager.get_db()
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except PyMongoError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database is currently unavailable. Please verify MongoDB connectivity.",
        ) from exc
