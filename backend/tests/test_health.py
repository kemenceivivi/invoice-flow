from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import main

client = TestClient(main.app)


def test_health_ok(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(main, "DATABASE_PATH", tmp_path / "test.db")

    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


def test_health_reports_unavailable_database(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # A directory cannot be opened as an SQLite database file.
    monkeypatch.setattr(main, "DATABASE_PATH", tmp_path)

    response = client.get("/api/health")

    assert response.status_code == 503
    assert response.json() == {"status": "error", "database": "error"}
