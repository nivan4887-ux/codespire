"""Application configuration loaded from environment variables."""

from __future__ import annotations

import logging
import os
import secrets
import tempfile
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

logger = logging.getLogger(__name__)

# Load .env from backend/ directory if present (never override explicit env vars)
BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


class Settings:
    """Typed runtime settings derived solely from environment variables."""

    def __init__(self) -> None:
        self.app_name: str = "ApplyFlow API"
        self.app_tagline: str = "Find the right job. Apply with intelligence."
        self.app_version: str = "2.0.0"

        self.mongodb_uri: str = os.getenv("MONGODB_URI", "").strip()
        self.database_name: str = os.getenv("DATABASE_NAME", "applyflow").strip() or "applyflow"

        raw_secret = os.getenv("JWT_SECRET", "").strip()
        if raw_secret:
            self.jwt_secret: str = raw_secret
            self.jwt_secret_ephemeral: bool = False
        else:
            self.jwt_secret = secrets.token_urlsafe(48)
            self.jwt_secret_ephemeral = True
            logger.warning(
                "JWT_SECRET is not set. Using an ephemeral runtime secret; "
                "set JWT_SECRET in .env for persistent sessions."
            )

        self.jwt_algorithm: str = os.getenv("JWT_ALGORITHM", "HS256").strip() or "HS256"
        self.access_token_expire_minutes: int = self._parse_int(
            "ACCESS_TOKEN_EXPIRE_MINUTES", default=1440, minimum=1
        )

        self.gemini_api_key: str = os.getenv("GEMINI_API_KEY", "").strip()
        self.gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash"

        frontend_url = os.getenv("FRONTEND_URL", "http://localhost:5173").strip()
        self.frontend_url: str = frontend_url or "http://localhost:5173"
        base_origins: list[str] = [
            origin.strip().rstrip("/")
            for origin in self.frontend_url.split(",")
            if origin.strip()
        ] or ["http://localhost:5173"]
        # Always include the production ApplyFlow frontend origin alongside FRONTEND_URL.
        for prod_origin in ("https://applyflow-blush-tau.vercel.app",):
            if prod_origin not in base_origins:
                base_origins.append(prod_origin)
        # Automatically include the matching loopback alias (localhost <-> 127.0.0.1) for local dev.
        expanded_origins: list[str] = []
        for origin in base_origins:
            if origin not in expanded_origins:
                expanded_origins.append(origin)
            if "://localhost:" in origin:
                alias = origin.replace("://localhost:", "://127.0.0.1:")
                if alias not in expanded_origins:
                    expanded_origins.append(alias)
            elif "://127.0.0.1:" in origin:
                alias = origin.replace("://127.0.0.1:", "://localhost:")
                if alias not in expanded_origins:
                    expanded_origins.append(alias)
        self.cors_origins: list[str] = expanded_origins

        self.max_upload_size_mb: int = self._parse_int(
            "MAX_UPLOAD_SIZE_MB", default=5, minimum=1
        )
        self.max_upload_size_bytes: int = self.max_upload_size_mb * 1024 * 1024

        self.uploads_dir, self.artifacts_dir, self.is_serverless = self._configure_storage_dirs()

        # Phase 3: Job sources & scheduling
        raw_boards = os.getenv("GREENHOUSE_BOARDS", "").strip()
        self.greenhouse_boards: list[str] = [
            board.strip() for board in raw_boards.split(",") if board.strip()
        ]
        raw_lever = os.getenv("LEVER_BOARDS", "").strip()
        self.lever_boards: list[str] = [
            board.strip() for board in raw_lever.split(",") if board.strip()
        ]
        self.job_sync_interval_minutes: int = self._parse_int(
            "JOB_SYNC_INTERVAL_MINUTES", default=60, minimum=5
        )
        self.max_jobs_per_source: int = self._parse_int(
            "MAX_JOBS_PER_SOURCE", default=250, minimum=10
        )
        self.enable_scheduler: bool = self._parse_bool("ENABLE_SCHEDULER", default=False)

        # Phase 3: Automation worker guardrails
        self.automation_worker_enabled: bool = self._parse_bool(
            "AUTOMATION_WORKER_ENABLED", default=False
        )
        self.max_auto_applies_per_day: int = self._parse_int(
            "MAX_AUTO_APPLIES_PER_DAY", default=10, minimum=1
        )
        self.playwright_headless: bool = self._parse_bool("PLAYWRIGHT_HEADLESS", default=True)

        # Phase 3: Encryption key for OAuth tokens at rest
        self.token_encryption_key: str = os.getenv("TOKEN_ENCRYPTION_KEY", "").strip()

        # Phase 3: Google Gmail OAuth 2.0 (optional)
        self.google_oauth_client_id: str = os.getenv("GOOGLE_OAUTH_CLIENT_ID", "").strip()
        self.google_oauth_client_secret: str = os.getenv("GOOGLE_OAUTH_CLIENT_SECRET", "").strip()
        self.google_oauth_redirect_uri: str = (
            os.getenv(
                "GOOGLE_OAUTH_REDIRECT_URI",
                "http://localhost:8000/integrations/gmail/callback",
            ).strip()
        )

    @staticmethod
    def _is_serverless_environment() -> bool:
        """Detect Vercel or read-only serverless runtimes where BASE_DIR is not writable."""
        return bool(
            os.getenv("VERCEL")
            or os.getenv("VERCEL_ENV")
            or os.getenv("AWS_LAMBDA_FUNCTION_NAME")
            or str(BASE_DIR).startswith("/var/task")
        )

    @classmethod
    def _configure_storage_dirs(cls) -> tuple[Path, Path, bool]:
        """Resolve writable runtime directories while preserving local dev paths.

        On Vercel/serverless environments, /var/task is read-only so runtime files
        use /tmp/applyflow/ (ephemeral — not assumed to persist across invocations).
        MongoDB remains the source of truth for resume metadata and extracted text.
        """
        is_serverless = cls._is_serverless_environment()
        if is_serverless:
            uploads_dir = Path("/tmp/applyflow/uploads")
        else:
            uploads_dir = BASE_DIR / "uploads"
        artifacts_dir = uploads_dir / "artifacts"

        try:
            uploads_dir.mkdir(parents=True, exist_ok=True)
            artifacts_dir.mkdir(parents=True, exist_ok=True)
            return uploads_dir, artifacts_dir, is_serverless
        except OSError as exc:
            fallback_uploads = Path(tempfile.gettempdir()) / "applyflow" / "uploads"
            fallback_artifacts = fallback_uploads / "artifacts"
            logger.warning(
                "Storage directory %s is not writable (%s); falling back to %s",
                uploads_dir,
                exc,
                fallback_uploads,
            )
            try:
                fallback_uploads.mkdir(parents=True, exist_ok=True)
                fallback_artifacts.mkdir(parents=True, exist_ok=True)
            except OSError as fallback_exc:
                logger.warning(
                    "Fallback temp storage directory %s is not writable (%s); "
                    "continuing without local disk cache.",
                    fallback_uploads,
                    fallback_exc,
                )
            return fallback_uploads, fallback_artifacts, True

    @staticmethod
    def _parse_int(env_name: str, default: int, minimum: int = 1) -> int:
        raw = os.getenv(env_name, "").strip()
        if not raw:
            return default
        try:
            value = int(raw)
        except ValueError:
            logger.warning("Invalid integer for %s=%r; falling back to %d", env_name, raw, default)
            return default
        return max(value, minimum)

    @staticmethod
    def _parse_bool(env_name: str, default: bool = False) -> bool:
        raw = os.getenv(env_name, "").strip().lower()
        if not raw:
            return default
        return raw in {"1", "true", "yes", "on"}

    @property
    def gemini_enabled(self) -> bool:
        return bool(self.gemini_api_key)

    @property
    def gmail_oauth_enabled(self) -> bool:
        return bool(self.google_oauth_client_id and self.google_oauth_client_secret)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
