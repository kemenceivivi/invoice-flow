from collections.abc import Iterator
from dataclasses import replace
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings, load_settings
from app.db.repositories import NewInvoice, get_or_create_partner
from app.db.session import init_db, make_engine, make_session_factory
from app.extraction.normalize.tax_ids import tax_key
from app.main import create_app
from tests.fakes import FakeMnb


@pytest.fixture
def session_factory(tmp_path: Path) -> Iterator[sessionmaker[Session]]:
    engine = make_engine(tmp_path / "test.db")
    init_db(engine)
    yield make_session_factory(engine)
    engine.dispose()


@pytest.fixture
def new_invoice(session_factory: sessionmaker[Session]) -> NewInvoice:
    key = tax_key("12345678-2-41")
    assert key is not None
    with session_factory.begin() as s:
        partner_id = get_or_create_partner(s, key).id
    return NewInvoice(
        invoice_number="ASZ-2026/0142",
        issuer_name="Alfa Szerviz Kft.",
        issuer_tax_id="12345678-2-41",
        buyer_name="Nordwind Solutions Kft.",
        buyer_tax_id="26481937-2-43",
        issue_date=date(2026, 3, 1),
        fulfillment_date=date(2026, 3, 1),
        due_date=date(2026, 3, 15),
        currency="HUF",
        gross_amount=Decimal("1234567"),
        direction="incoming",
        partner_id=partner_id,
        partner_name="Alfa Szerviz Kft.",
    )


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return replace(
        load_settings({}),
        database_path=tmp_path / "data" / "invoiceflow.db",
        files_dir=tmp_path / "data" / "files",
        static_dir=tmp_path / "no-static",
    )


@pytest.fixture
def fake_mnb() -> FakeMnb:
    mnb = FakeMnb()
    mnb.quotes("PLN", {date(2026, 3, 13): "89.00"})
    mnb.quotes("GBP", {date(2026, 3, 20): "460.00"})
    mnb.quotes("EUR", {date(2026, 3, 10): "390.00", date(2026, 3, 12): "391.00"})
    return mnb


@pytest.fixture
def client(settings: Settings, fake_mnb: FakeMnb) -> Iterator[TestClient]:
    app = create_app(settings, mnb=fake_mnb, start_worker=False)
    with TestClient(app) as c:
        yield c
