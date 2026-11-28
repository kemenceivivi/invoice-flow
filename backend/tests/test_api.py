from fastapi.testclient import TestClient

from tests.api_helpers import process, upload


def test_report_after_processing(client: TestClient) -> None:
    upload(client, "hu_table", "gb_buyer_first", "proforma")
    process(client)
    rep = client.get("/api/report").json()
    assert {p["name"] for p in rep["partners"]}
    assert all(isinstance(m["incoming"], int) for m in rep["months"])
    assert rep["excluded"]["error"] == 1


def test_document_row_shape(client: TestClient) -> None:
    upload(client, "pl_faktura")
    process(client)
    [row] = client.get("/api/documents").json()
    inv = row["invoice"]
    assert row["status"] == "completed" and inv["currency"] == "PLN"
    assert isinstance(inv["gross_amount"], str)
    assert isinstance(inv["gross_huf"], int) and inv["fx_date"] and inv["partner"]["name"]


def test_review_row_shows_extracted_values_without_huf(client: TestClient) -> None:
    upload(client, "conflicting_totals")
    process(client)
    [row] = client.get("/api/documents").json()
    assert row["status"] == "review" and row["invoice"]["invoice_number"] == "KK-2026-0901"
    assert row["invoice"]["gross_huf"] is None
    assert {i["code"] for i in row["issues"]} >= {"ambiguous_field"}


def test_duplicate_points_to_original(client: TestClient) -> None:
    upload(client, "hu_table", "hu_table_resaved")
    process(client)
    # Both files are processed in parallel, so either may become the original.
    rows = client.get("/api/documents").json()
    [original] = [r for r in rows if r["status"] == "completed"]
    [copy] = [r for r in rows if r["status"] == "duplicate"]
    assert copy["duplicate_of"] == original["id"]


def test_document_detail_has_extraction(client: TestClient) -> None:
    [f] = upload(client, "hu_table").json()["files"]
    process(client)
    detail = client.get(f"/api/documents/{f['document_id']}").json()
    assert detail["extraction"]["final"]["method"] == "rules"
    assert client.get("/api/documents/9999").json()["error"]["code"] == "not_found"


def test_pdf_download_and_404(client: TestClient) -> None:
    [f] = upload(client, "hu_table").json()["files"]
    r = client.get(f"/api/documents/{f['document_id']}/pdf")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert r.headers["content-disposition"].startswith("inline")
    assert r.content.startswith(b"%PDF-")
    assert client.get("/api/documents/9999/pdf").status_code == 404


def test_settings_reports_llm_disabled(client: TestClient) -> None:
    assert client.get("/api/settings").json() == {
        "llm_enabled": False,
        "llm_model": "google/gemini-2.5-flash",
    }


def test_unknown_route_uses_error_format(client: TestClient) -> None:
    r = client.get("/api/nope")
    assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"
