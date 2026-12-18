"""Pytest fixtures for ApplyFlow backend tests (no external services required)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import mongomock
import pytest
from fastapi.testclient import TestClient

# Ensure backend/ is on sys.path for imports.
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Set deterministic test environment variables before importing app config.
os.environ["JWT_SECRET"] = "test-secret-key-for-applyflow-unit-tests-only-123456"
os.environ["GEMINI_API_KEY"] = ""
os.environ["GREENHOUSE_BOARDS"] = ""
os.environ["LEVER_BOARDS"] = ""
os.environ["MONGODB_URI"] = ""
os.environ["DATABASE_NAME"] = "applyflow_test"

from app.config import get_settings  # noqa: E402
from app.database import db_manager, get_database  # noqa: E402
from app.main import create_app  # noqa: E402


@pytest.fixture()
def test_db():
    """Provide a fresh isolated mongomock database per test."""
    client = mongomock.MongoClient()
    db = client["applyflow_test"]
    db_manager.set_database(db, client=client)
    yield db
    client.close()


@pytest.fixture()
def client(test_db, tmp_path):
    """Provide a FastAPI TestClient wired to the isolated test database and temp uploads dir."""
    get_settings.cache_clear()
    settings = get_settings()
    settings.uploads_dir = tmp_path / "uploads"
    settings.uploads_dir.mkdir(parents=True, exist_ok=True)
    settings.gemini_api_key = ""
    settings.greenhouse_boards = []
    settings.lever_boards = []
    settings.mongodb_uri = ""

    app = create_app()
    app.dependency_overrides[get_database] = lambda: test_db

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()
