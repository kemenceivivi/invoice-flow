from dataclasses import replace
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import load_settings
from app.main import create_app


def _client(database_path: Path) -> TestClient:
    return TestClient(create_app(replace(load_settings({}), database_path=database_path)))


def test_health_ok(tmp_path: Path) -> None:
    response = _client(tmp_path / "test.db").get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


def test_health_reports_unavailable_database(tmp_path: Path) -> None:
    # A directory cannot be opened as an SQLite database file.
    response = _client(tmp_path).get("/api/health")

    assert response.status_code == 503
    assert response.json() == {"status": "error", "database": "error"}
