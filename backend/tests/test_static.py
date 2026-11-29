from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


@pytest.fixture
def static_client(settings: Settings, tmp_path: Path) -> TestClient:
    static_dir = tmp_path / "static"
    (static_dir / "assets").mkdir(parents=True)
    (static_dir / "index.html").write_text("<html></html>")
    (static_dir / "assets" / "app.js").write_text("export {};")
    return TestClient(create_app(replace(settings, static_dir=static_dir), start_worker=False))


@pytest.mark.parametrize("path", ["/", "/assets/app.js"])
def test_frontend_files_must_be_revalidated(static_client: TestClient, path: str) -> None:
    response = static_client.get(path)

    assert response.status_code == 200
    assert response.headers.get("cache-control") == "no-cache"


def test_unchanged_frontend_file_is_not_sent_again(static_client: TestClient) -> None:
    etag = static_client.get("/assets/app.js").headers["etag"]

    response = static_client.get("/assets/app.js", headers={"If-None-Match": etag})

    assert response.status_code == 304
    assert response.headers.get("cache-control") == "no-cache"
