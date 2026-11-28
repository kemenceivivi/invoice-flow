from dataclasses import replace
from datetime import date
from decimal import Decimal
from typing import Any

from app.domain.company import Classification, classify
from app.domain.dedup import diff, invoice_number_key
from app.extraction.schema import InvoiceFields, Issue


def inv(
    issuer: tuple[str, str | None] = ("Alfa Kft.", "12345678-2-41"),
    buyer: tuple[str, str | None] = ("Nordwind Solutions Kft.", "26481937-2-43"),
    **kw: Any,
) -> InvoiceFields:
    return InvoiceFields(
        invoice_number="A-1",
        issuer_name=issuer[0],
        issuer_tax_id=issuer[1],
        buyer_name=buyer[0],
        buyer_tax_id=buyer[1],
        issue_date=None,
        fulfillment_date=None,
        due_date=None,
        currency="HUF",
        gross_amount=Decimal("100"),
        **kw,
    )


def test_incoming_when_we_are_buyer() -> None:
    c = classify(inv(), "…26481937-2-43…")
    assert isinstance(c, Classification)
    assert c.direction == "incoming" and c.partner_key.key == "HU12345678"
    assert c.partner_name == "Alfa Kft."


def test_outgoing_with_eu_vat_form() -> None:
    c = classify(
        inv(issuer=("Nordwind Solutions Kft.", "HU26481937"), buyer=("Beta GmbH", "DE123456789")),
        "HU26481937",
    )
    assert isinstance(c, Classification)
    assert c.direction == "outgoing" and c.partner_key.key == "DE123456789"


def test_name_fallback_only_when_unambiguous() -> None:
    c = classify(inv(buyer=("NORDWIND SOLUTIONS KFT.", None)), "NORDWIND SOLUTIONS KFT.")
    assert isinstance(c, Classification) and c.direction == "incoming"


def test_we_on_both_sides() -> None:
    r = classify(inv(issuer=("Nordwind Solutions Kft.", "26481937-2-43")), "26481937-2-43")
    assert isinstance(r, Issue) and r.code == "own_company_role_unclear"
    assert r.severity == "uncertain"


def test_we_nowhere_in_text() -> None:
    r = classify(inv(buyer=("Gamma Kft.", "87654321-2-42")), "Alfa Kft. Gamma Kft.")
    assert isinstance(r, Issue) and r.code == "own_company_missing" and r.severity == "fatal"


def test_partner_without_tax_id() -> None:
    r = classify(inv(issuer=("Alfa Kft.", None)), "26481937-2-43")
    assert isinstance(r, Issue) and r.code == "partner_tax_id_missing"


def test_dedup_key_and_diff() -> None:
    assert invoice_number_key(" nw-2026 / 0001 ") == "NW-2026/0001"
    assert diff(inv(), inv()) == []
    changed = replace(inv(), gross_amount=Decimal("101"), due_date=date(2026, 1, 1))
    assert diff(inv(), changed) == ["due_date", "gross_amount"]
