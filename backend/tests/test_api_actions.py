from fastapi.testclient import TestClient

from app.config import Settings
from app.db.repositories import get_document
from tests.api_helpers import process, upload


def _set(client: TestClient, doc_id: int, status: str, retryable: bool = False) -> None:
    with client.app.state.session_factory.begin() as s:  # type: ignore[attr-defined]
        d = get_document(s, doc_id)
        assert d is not None
        d.status, d.retryable = status, retryable


def test_retry_only_retryable_errors(client: TestClient) -> None:
    [f] = upload(client, "hu_table").json()["files"]
    process(client)
    doc_id = f["document_id"]
    r = client.post(f"/api/documents/{doc_id}/retry")
    assert r.status_code == 409 and r.json()["error"]["code"] == "not_retryable"
    _set(client, doc_id, "error", retryable=True)
    assert client.post(f"/api/documents/{doc_id}/retry").status_code == 202
    assert client.get(f"/api/documents/{doc_id}").json()["status"] == "queued"
    assert client.post("/api/documents/9999/retry").status_code == 404


def test_fx_retry_wakes_worker(client: TestClient) -> None:
    worker = client.app.state.worker  # type: ignore[attr-defined]
    worker._wake.clear()
    assert client.post("/api/fx/retry").status_code == 202
    assert worker._wake.is_set()


def test_delete_original_removes_duplicates_and_file(
    client: TestClient, settings: Settings
) -> None:
    upload(client, "hu_table", "hu_table_resaved")
    process(client)
    original = next(d for d in client.get("/api/documents").json() if d["status"] == "completed")
    assert client.delete(f"/api/documents/{original['id']}").status_code == 204
    assert client.get("/api/documents").json() == []
    assert list(settings.files_dir.glob("*.pdf")) == []
    assert client.get("/api/report").json()["partners"] == []


def test_delete_refused_while_processing(client: TestClient) -> None:
    [f] = upload(client, "hu_table").json()["files"]
    r = client.delete(f"/api/documents/{f['document_id']}")
    assert r.status_code == 409 and r.json()["error"]["code"]
    assert client.delete("/api/documents").status_code == 409
    assert client.delete("/api/documents/9999").status_code == 404


def test_delete_all(client: TestClient, settings: Settings) -> None:
    upload(client, "hu_table", "pl_faktura", "proforma")
    process(client)
    assert client.delete("/api/documents").status_code == 204
    assert client.get("/api/documents").json() == []
    assert list(settings.files_dir.glob("*.pdf")) == []
