"""Tests for writable storage directory configuration on local and serverless runtimes."""

from __future__ import annotations

import errno
import tempfile
from pathlib import Path
from unittest.mock import patch

from app import config


def test_local_storage_dirs_use_backend_uploads(monkeypatch):
    monkeypatch.delenv("VERCEL", raising=False)
    monkeypatch.delenv("VERCEL_ENV", raising=False)
    monkeypatch.delenv("AWS_LAMBDA_FUNCTION_NAME", raising=False)

    settings = config.Settings()
    assert settings.is_serverless is False
    assert settings.uploads_dir == config.BASE_DIR / "uploads"
    assert settings.artifacts_dir == config.BASE_DIR / "uploads" / "artifacts"
    assert settings.uploads_dir.exists()
    assert settings.artifacts_dir.exists()


def test_vercel_serverless_uses_tmp_applyflow(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    created: list[Path] = []

    def fake_mkdir(self: Path, parents: bool = False, exist_ok: bool = False) -> None:
        created.append(self)

    with patch.object(Path, "mkdir", fake_mkdir):
        settings = config.Settings()

    assert settings.is_serverless is True
    assert settings.uploads_dir == Path("/tmp/applyflow/uploads")
    assert settings.artifacts_dir == Path("/tmp/applyflow/uploads/artifacts")
    assert created == [
        Path("/tmp/applyflow/uploads"),
        Path("/tmp/applyflow/uploads/artifacts"),
    ]


def test_readonly_base_dir_falls_back_to_tempdir(monkeypatch):
    monkeypatch.delenv("VERCEL", raising=False)
    monkeypatch.delenv("VERCEL_ENV", raising=False)
    monkeypatch.delenv("AWS_LAMBDA_FUNCTION_NAME", raising=False)

    expected_fallback = Path(tempfile.gettempdir()) / "applyflow" / "uploads"
    calls: list[Path] = []

    def fake_mkdir(self: Path, parents: bool = False, exist_ok: bool = False) -> None:
        calls.append(self)
        if self == config.BASE_DIR / "uploads" or self == config.BASE_DIR / "uploads" / "artifacts":
            raise OSError(errno.EROFS, "Read-only file system", str(self))

    with patch.object(Path, "mkdir", fake_mkdir):
        settings = config.Settings()

    assert settings.is_serverless is True
    assert settings.uploads_dir == expected_fallback
    assert settings.artifacts_dir == expected_fallback / "artifacts"
    assert settings.uploads_dir in calls
    assert settings.artifacts_dir in calls
