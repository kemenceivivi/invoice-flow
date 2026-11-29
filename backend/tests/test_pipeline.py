import hashlib
import shutil
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.db.repositories import get_document, register_upload
from app.extraction.rules import extract_rules
from app.extraction.schema import Extraction
from app.pdf.text import PdfText
from app.processing.pipeline import (
    LlmLimitReached,
    LlmUnavailable,
    PipelineDeps,
    process_document,
)

FIX = Path(__file__).parent / "fixtures" / "pdf"


def enqueue(deps: PipelineDeps, name: str) -> int:
    data = (FIX / f"{name}.pdf").read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    deps.files_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(FIX / f"{name}.pdf", deps.files_dir / f"{sha}.pdf")
    with deps.session_factory.begin() as s:
        doc, _ = register_upload(s, sha, f"{name}.pdf", len(data), "test")
        return doc.id


def status(deps: PipelineDeps, doc_id: int) -> tuple[str, list[str]]:
    with deps.session_factory() as s:
        d = get_document(s, doc_id)
        assert d is not None
        return d.status, [i["code"] for i in d.issues]


@pytest.fixture
def deps(session_factory: sessionmaker[Session], tmp_path: Path) -> PipelineDeps:
    return PipelineDeps(session_factory, tmp_path / "files", None)


def _llm_fills_fulfillment(pdf: PdfText, sha: str) -> Extraction:
    """A fake LLM that reads the fulfillment date from the issue date line."""
    rules = extract_rules(pdf)
    issued = rules.fields["issue_date"]
    fields = dict(rules.fields)
    fields["fulfillment_date"] = replace(issued, label="llm")
    issues = [i for i in rules.issues if i.field != "fulfillment_date"]
    return Extraction("llm", fields, dict(rules.totals), issues, rules.kind)


def _llm_down(pdf: PdfText, sha: str) -> Extraction:
    raise LlmUnavailable("timeout")


def test_good_invoice_waits_for_fx(deps: PipelineDeps) -> None:
    d = enqueue(deps, "hu_table")
    process_document(d, deps)
    assert status(deps, d) == ("waiting_fx", [])


@pytest.mark.parametrize(
    "name,code",
    [
        ("proforma", "not_invoice"),
        ("no_text", "no_text"),
        ("encrypted", "encrypted"),
        ("not_ours", "own_company_missing"),
    ],
)
def test_fatal_errors_are_not_retryable(deps: PipelineDeps, name: str, code: str) -> None:
    d = enqueue(deps, name)
    process_document(d, deps)
    assert status(deps, d) == ("error", [code])
    with deps.session_factory() as s:
        doc = get_document(s, d)
        assert doc is not None and doc.retryable is False


def test_uncertain_without_llm_goes_to_review(deps: PipelineDeps) -> None:
    d = enqueue(deps, "conflicting_totals")
    process_document(d, deps)
    assert status(deps, d)[0] == "review"


def test_llm_fallback_used_when_uncertain(deps: PipelineDeps) -> None:
    deps = replace(deps, llm=_llm_fills_fulfillment)
    d = enqueue(deps, "no_fulfillment")
    process_document(d, deps)
    assert status(deps, d) == ("waiting_fx", [])
    with deps.session_factory() as s:
        doc = get_document(s, d)
        assert doc is not None and doc.extraction_method == "llm"
        assert doc.extraction is not None and doc.extraction["alternate"]["method"] == "rules"


def test_llm_unavailable_is_retryable_and_keeps_rules(deps: PipelineDeps) -> None:
    deps = replace(deps, llm=_llm_down)
    d = enqueue(deps, "no_fulfillment")
    process_document(d, deps)
    assert status(deps, d) == ("error", ["llm_unavailable"])
    with deps.session_factory() as s:
        doc = get_document(s, d)
        assert doc is not None and doc.retryable is True
        assert doc.extraction is not None and doc.extraction["final"]["method"] == "rules"


def test_llm_limit_is_reported_and_retryable(deps: PipelineDeps) -> None:
    def limited(pdf: PdfText, sha: str) -> Extraction:
        raise LlmLimitReached("200 calls today")

    deps = replace(deps, llm=limited)
    d = enqueue(deps, "no_fulfillment")
    process_document(d, deps)
    assert status(deps, d) == ("error", ["llm_limit_reached"])
    with deps.session_factory() as s:
        doc = get_document(s, d)
        assert doc is not None and doc.retryable is True


def test_same_invoice_other_file_is_duplicate_with_mismatch(deps: PipelineDeps) -> None:
    a, b, c = (enqueue(deps, n) for n in ("hu_table", "hu_table_resaved", "hu_table_other_total"))
    for d in (a, b, c):
        process_document(d, deps)
    assert status(deps, b) == ("duplicate", [])
    assert status(deps, c) == ("duplicate", ["duplicate_mismatch"])


def test_same_invoice_two_files_concurrently(deps: PipelineDeps) -> None:
    a, b = enqueue(deps, "hu_table"), enqueue(deps, "hu_table_resaved")
    with ThreadPoolExecutor(2) as ex:
        list(ex.map(lambda d: process_document(d, deps), [a, b]))
    assert sorted(status(deps, d)[0] for d in (a, b)) == ["duplicate", "waiting_fx"]


def test_unexpected_exception_is_retryable_internal(
    deps: PipelineDeps, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(pdf: PdfText) -> Extraction:
        raise RuntimeError("bug")

    monkeypatch.setattr("app.processing.pipeline.extract_rules", boom)
    d = enqueue(deps, "hu_table")
    process_document(d, deps)
    assert status(deps, d) == ("error", ["internal"])


