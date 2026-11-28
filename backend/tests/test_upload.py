from fastapi.testclient import TestClient

from tests.api_helpers import FIX, upload


def test_upload_accepts_and_reports_per_file(client: TestClient) -> None:
    r = upload(client, "hu_table", "not_a_pdf")
    assert r.status_code == 202
    assert [f["outcome"] for f in r.json()["files"]] == ["accepted", "rejected"]
    assert r.json()["files"][1]["error"]["code"] == "not_pdf"
    assert r.json()["files"][0]["status"] == "queued" and r.json()["batch_id"]


def test_same_file_twice_in_one_request(client: TestClient) -> None:
    r = upload(client, "hu_table", "hu_table")
    assert [f["outcome"] for f in r.json()["files"]] == ["accepted", "already_uploaded"]
    assert len(client.get("/api/documents").json()) == 1


def test_upload_many_files_in_one_request(client: TestClient) -> None:
    base = (FIX / "hu_table.pdf").read_bytes()
    files = [
        ("files", (f"f{i}.pdf", base + f"\n%{i}".encode(), "application/pdf")) for i in range(100)
    ]
    r = client.post("/api/uploads", files=files)
    assert r.status_code == 202
    assert sum(f["outcome"] == "accepted" for f in r.json()["files"]) == 100


def test_no_files_is_400(client: TestClient) -> None:
    r = client.post("/api/uploads")
    assert r.status_code == 400 and r.json()["error"]["code"]


def test_too_large_is_rejected(client: TestClient) -> None:
    big = b"%PDF-1.4\n" + b"0" * (21 * 1024 * 1024)
    r = client.post("/api/uploads", files=[("files", ("big.pdf", big, "application/pdf"))])
    assert r.status_code == 202 and r.json()["files"][0]["error"]["code"] == "too_large"
