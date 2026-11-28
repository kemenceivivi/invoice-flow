from pathlib import Path

import httpx
from fastapi.testclient import TestClient

FIX = Path(__file__).parent / "fixtures" / "pdf"


def upload(client: TestClient, *names: str) -> httpx.Response:
    files = [
        ("files", (f"{n}.pdf", (FIX / f"{n}.pdf").read_bytes(), "application/pdf")) for n in names
    ]
    return client.post("/api/uploads", files=files)


def process(client: TestClient) -> None:
    client.app.state.worker.run_once()  # type: ignore[attr-defined]
