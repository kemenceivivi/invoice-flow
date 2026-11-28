from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from itertools import count

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.db.models import Invoice
from app.db.repositories import (
    NewInvoice,
    get_document,
    get_or_create_partner,
    insert_invoice,
    load_coverage,
    register_upload,
)
from app.extraction.normalize.tax_ids import tax_key
from app.fx.rates import DateRange
from app.processing.fx_stage import run_fx_stage
from tests.fakes import FakeMnb

_numbers = count(1)


@dataclass
class Env:
    sf: sessionmaker[Session]
    mnb: FakeMnb

    def waiting(self, currency: str, *, fulfillment: date, gross: str) -> int:
        n = next(_numbers)
        key = tax_key("12345678-2-41")
        assert key is not None
        with self.sf.begin() as s:
            partner = get_or_create_partner(s, key)
            inv = insert_invoice(
                s,
                NewInvoice(
                    invoice_number=f"FX-{n}",
                    issuer_name="Alfa Kft.",
                    issuer_tax_id="12345678-2-41",
                    buyer_name="Nordwind Solutions Kft.",
                    buyer_tax_id="26481937-2-43",
                    issue_date=fulfillment,
                    fulfillment_date=fulfillment,
                    due_date=fulfillment,
                    currency=currency,
                    gross_amount=Decimal(gross),
                    direction="incoming",
                    partner_id=partner.id,
                    partner_name="Alfa Kft.",
                ),
            )
            doc, _ = register_upload(s, f"{n:064d}", f"{n}.pdf", 1, "b")
            doc.status, doc.invoice_id = "waiting_fx", inv.id
            return doc.id

    def state(self, doc_id: int) -> tuple[object, ...]:
        with self.sf() as s:
            doc = get_document(s, doc_id)
            assert doc is not None and doc.invoice_id is not None
            inv = s.get(Invoice, doc.invoice_id)
            assert inv is not None
            return (doc.status, inv.fx_rate, inv.fx_unit, inv.fx_date, inv.gross_huf)

    def status(self, doc_id: int) -> tuple[str, list[str]]:
        with self.sf() as s:
            doc = get_document(s, doc_id)
            assert doc is not None
            return doc.status, [i["code"] for i in doc.issues]

    def coverage(self, currency: str) -> list[DateRange]:
        with self.sf() as s:
            return load_coverage(s, currency)


@pytest.fixture
def env(session_factory: sessionmaker[Session]) -> Env:
    return Env(session_factory, FakeMnb())


def test_huf_completes_without_calls(env: Env) -> None:
    doc = env.waiting("HUF", fulfillment=date(2026, 3, 14), gross="1000")
    run_fx_stage(env.sf, env.mnb, today=date(2026, 4, 1))
    assert env.state(doc) == ("completed", Decimal("1"), 1, date(2026, 3, 14), 1000)
    assert env.mnb.calls == []


def test_saturday_uses_friday_and_one_call_per_currency(env: Env) -> None:
    a = env.waiting("EUR", fulfillment=date(2026, 3, 14), gross="100.00")  # Saturday
    b = env.waiting("EUR", fulfillment=date(2026, 3, 16), gross="10.00")
    env.mnb.quotes("EUR", {date(2026, 3, 13): "390.10", date(2026, 3, 16): "391.00"})
    run_fx_stage(env.sf, env.mnb, today=date(2026, 4, 1))
    assert env.state(a) == ("completed", Decimal("390.10"), 1, date(2026, 3, 13), 39010)
    assert env.state(b)[4] == 3910
    assert len(env.mnb.calls) == 1


def test_second_run_does_not_refetch(env: Env) -> None:
    env.mnb.quotes("EUR", {date(2026, 3, 16): "391.00"})
    env.waiting("EUR", fulfillment=date(2026, 3, 16), gross="10.00")
    run_fx_stage(env.sf, env.mnb, today=date(2026, 4, 1))
    calls = len(env.mnb.calls)
    doc = env.waiting("EUR", fulfillment=date(2026, 3, 16), gross="20.00")
    run_fx_stage(env.sf, env.mnb, today=date(2026, 4, 1))
    assert len(env.mnb.calls) == calls and env.state(doc)[4] == 7820


def test_mnb_outage_then_recovery(env: Env) -> None:
    doc = env.waiting("EUR", fulfillment=date(2026, 3, 16), gross="10.00")
    env.mnb.quotes("EUR", {date(2026, 3, 16): "391.00"})
    env.mnb.fail_times = 1
    run_fx_stage(env.sf, env.mnb, today=date(2026, 4, 1))
    assert env.status(doc) == ("waiting_fx", ["fx_unavailable"]) and env.coverage("EUR") == []
    run_fx_stage(env.sf, env.mnb, today=date(2026, 4, 1))
    assert env.status(doc) == ("completed", [])
    run_fx_stage(env.sf, env.mnb, today=date(2026, 4, 1))
    assert len([c for c in env.mnb.calls if c.ok]) == 1


def test_future_fulfillment_waits(env: Env) -> None:
    doc = env.waiting("EUR", fulfillment=date(2026, 5, 1), gross="1")
    run_fx_stage(env.sf, env.mnb, today=date(2026, 4, 1))
    assert env.status(doc) == ("waiting_fx", ["fx_future_date"])


def test_today_without_quote_waits_then_completes(env: Env) -> None:
    doc = env.waiting("EUR", fulfillment=date(2026, 4, 1), gross="1.00")
    env.mnb.quotes("EUR", {date(2026, 3, 31): "390.00"})
    run_fx_stage(env.sf, env.mnb, today=date(2026, 4, 1))
    assert env.status(doc) == ("waiting_fx", ["fx_future_date"])
    env.mnb.quotes("EUR", {date(2026, 4, 1): "392.00"})
    run_fx_stage(env.sf, env.mnb, today=date(2026, 4, 1))
    assert env.state(doc)[1] == Decimal("392.00")


def test_unsupported_currency_is_error_and_invoice_removed(env: Env) -> None:
    doc = env.waiting("XAU", fulfillment=date(2026, 3, 16), gross="1")
    run_fx_stage(env.sf, env.mnb, today=date(2026, 4, 1))
    assert env.status(doc) == ("error", ["unsupported_currency"])
    with env.sf() as s:
        assert s.scalars(select(Invoice)).all() == []
        d = get_document(s, doc)
        assert d is not None and d.invoice_id is None and d.retryable is False


def test_lookback_doubles_when_no_quote_in_ten_days(env: Env) -> None:
    f = date(2026, 3, 16)
    doc = env.waiting("EUR", fulfillment=f, gross="1.00")
    env.mnb.quotes("EUR", {date(2026, 2, 28): "388.00"})  # 16 days before
    run_fx_stage(env.sf, env.mnb, today=date(2026, 4, 1))
    starts = [(f - c.start).days for c in env.mnb.calls]
    assert starts == [10, 20]
    assert env.state(doc)[3] == date(2026, 2, 28)
