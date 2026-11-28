"""Rule-based extraction against the local, git-ignored reference data (16 real invoices).

The test pairs each PDF with its reference by file name; only the test does this, the
application never relies on file names.
"""

import json
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from app.domain.company import Classification, classify
from app.extraction.rules import extract_rules
from app.pdf.text import read_pdf
from tests.compare import same

ROOT = Path(__file__).resolve().parents[2]
EXPECTED = Path(__file__).parent / "data" / "expected_invoices.json"
INVOICES = ROOT / "invoices"

KEY_MAP = {
    "szamlaszam": "invoice_number",
    "kiallito": "issuer_name",
    "kiallito_adoszam": "issuer_tax_id",
    "vevo": "buyer_name",
    "vevo_adoszam": "buyer_tax_id",
    "kiallitas": "issue_date",
    "teljesites": "fulfillment_date",
    "hatarido": "due_date",
    "penznem": "currency",
    "brutto": "gross_amount",
}
DATE_FIELDS = frozenset({"issue_date", "fulfillment_date", "due_date"})
DIRECTIONS = {"bejovo": "incoming", "kimeno": "outgoing"}


def _expected_value(field: str, value: Any) -> Any:
    if value is None:
        return None
    if field in DATE_FIELDS:
        return date.fromisoformat(value)
    if field == "gross_amount":
        return Decimal(str(value))
    return value


@pytest.mark.skipif(not EXPECTED.exists(), reason="expected_invoices.json is not available")
def test_reference_invoices() -> None:
    references: dict[str, dict[str, Any]] = json.loads(EXPECTED.read_text(encoding="utf-8"))
    problems: list[str] = []
    for file_name, reference in sorted(references.items()):
        pdf = read_pdf(INVOICES / file_name)
        got = extract_rules(pdf).to_fields()
        for key, field in KEY_MAP.items():
            expected = _expected_value(field, reference.get(key))
            actual = getattr(got, field)
            if not same(field, actual, expected):
                problems.append(f"{file_name} {field}: {actual!r} != {expected!r}")
        c = classify(got, pdf.full_text())
        direction = c.direction if isinstance(c, Classification) else c.code
        if direction != DIRECTIONS.get(reference.get("irany", "")):
            problems.append(f"{file_name} irany: {direction!r} != {reference.get('irany')!r}")
    assert not problems, f"{len(problems)} eltérés:\n" + "\n".join(problems)
