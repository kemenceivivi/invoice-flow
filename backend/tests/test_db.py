from dataclasses import replace
from datetime import date

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from app.db.models import Document, Invoice, Partner
from app.db.repositories import (
    DuplicateInvoiceError,
    NewInvoice,
    add_coverage,
    claim_queued,
    delete_document,
    get_document,
    insert_invoice,
    load_coverage,
    mark_interrupted,
    register_upload,
)
from app.fx.rates import DateRange

SF = sessionmaker[Session]


def test_wal_mode(session_factory: SF) -> None:
    with session_factory() as s:
        assert s.execute(text("PRAGMA journal_mode")).scalar() == "wal"


def test_register_upload_outcomes(session_factory: SF) -> None:
    with session_factory.begin() as s:
        d, o1 = register_upload(s, "a" * 64, "x.pdf", 10, "b1")
        _, o2 = register_upload(s, "a" * 64, "y.pdf", 10, "b2")
        d.status, d.retryable = "error", True
        _, o3 = register_upload(s, "a" * 64, "z.pdf", 10, "b3")
    assert (o1, o2, o3) == ("accepted", "already_uploaded", "requeued")


def test_claim_queued_is_exclusive(session_factory: SF) -> None:
    with session_factory.begin() as s:
        for i in range(5):
            register_upload(s, f"{i:064d}", f"{i}.pdf", 1, "b")
    with session_factory.begin() as s1:
        first = claim_queued(s1, 3)
    with session_factory.begin() as s2:
        second = claim_queued(s2, 3)
    assert len(first) == 3 and len(second) == 2 and not set(first) & set(second)


def test_duplicate_invoice_raises_with_existing(
    session_factory: SF, new_invoice: NewInvoice
) -> None:
    with session_factory.begin() as s:
        a = insert_invoice(s, new_invoice)
        with pytest.raises(DuplicateInvoiceError) as exc:
            insert_invoice(s, replace(new_invoice, invoice_number=" " + new_invoice.invoice_number))
        assert exc.value.existing.id == a.id


def test_coverage_merges(session_factory: SF) -> None:
    with session_factory.begin() as s:
        add_coverage(s, "EUR", DateRange(date(2026, 3, 1), date(2026, 3, 5)))
        add_coverage(s, "EUR", DateRange(date(2026, 3, 6), date(2026, 3, 9)))
        assert load_coverage(s, "EUR") == [DateRange(date(2026, 3, 1), date(2026, 3, 9))]


def test_mark_interrupted(session_factory: SF) -> None:
    with session_factory.begin() as s:
        busy, _ = register_upload(s, "b" * 64, "busy.pdf", 1, "b")
        waiting, _ = register_upload(s, "c" * 64, "queued.pdf", 1, "b")
        busy.status = "processing"
        busy_id, waiting_id = busy.id, waiting.id
    with session_factory.begin() as s:
        assert mark_interrupted(s) == 1
    with session_factory() as s:
        d = get_document(s, busy_id)
        assert d is not None and (d.status, d.retryable) == ("error", True)
        assert [i["code"] for i in d.issues] == ["interrupted"]
        queued = get_document(s, waiting_id)
        assert queued is not None and queued.status == "queued"


def test_delete_original_removes_invoice_duplicates_and_orphan_partner(
    session_factory: SF, new_invoice: NewInvoice
) -> None:
    with session_factory.begin() as s:
        original, _ = register_upload(s, "d" * 64, "a.pdf", 1, "b")
        copy, _ = register_upload(s, "e" * 64, "b.pdf", 1, "b")
        inv = insert_invoice(s, new_invoice)
        original.status, original.invoice_id = "completed", inv.id
        copy.status, copy.invoice_id = "duplicate", inv.id
        original_id = original.id
    with session_factory.begin() as s:
        removed = delete_document(s, original_id)
    assert sorted(removed) == ["d" * 64, "e" * 64]
    with session_factory() as s:
        assert s.query(Document).count() == 0
        assert s.query(Invoice).count() == 0
        assert s.query(Partner).count() == 0


def test_delete_duplicate_keeps_original(session_factory: SF, new_invoice: NewInvoice) -> None:
    with session_factory.begin() as s:
        original, _ = register_upload(s, "f" * 64, "a.pdf", 1, "b")
        copy, _ = register_upload(s, "0" * 64, "b.pdf", 1, "b")
        inv = insert_invoice(s, new_invoice)
        original.status, original.invoice_id = "completed", inv.id
        copy.status, copy.invoice_id = "duplicate", inv.id
        copy_id = copy.id
    with session_factory.begin() as s:
        assert delete_document(s, copy_id) == ["0" * 64]
    with session_factory() as s:
        assert s.query(Document).count() == 1 and s.query(Invoice).count() == 1
