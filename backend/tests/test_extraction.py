from pathlib import Path

import pytest

from app.domain.company import Classification, classify
from app.extraction.rules import extract_rules
from app.extraction.validate import validate
from app.pdf.text import read_pdf
from tests.compare import same
from tests.fixtures.specs import SPECS, FixtureSpec

FIX = Path(__file__).parent / "fixtures" / "pdf"
FIELDS = (
    "invoice_number",
    "issuer_name",
    "issuer_tax_id",
    "buyer_name",
    "buyer_tax_id",
    "issue_date",
    "fulfillment_date",
    "due_date",
    "currency",
    "gross_amount",
)


@pytest.mark.parametrize("spec", [s for s in SPECS if s.expected], ids=lambda s: s.name)
def test_fixture_extraction(spec: FixtureSpec) -> None:
    assert spec.expected is not None
    pdf = read_pdf(FIX / f"{spec.name}.pdf")
    e = extract_rules(pdf)
    got = e.to_fields()
    diffs = [
        f"{f}: {getattr(got, f)!r} != {getattr(spec.expected, f)!r}"
        for f in FIELDS
        if not same(f, getattr(got, f), getattr(spec.expected, f))
    ]
    c = classify(got, pdf.full_text())
    direction = c.direction if isinstance(c, Classification) else None
    if direction != spec.expected.direction:
        diffs.append(f"direction: {direction!r} != {spec.expected.direction!r}")
    assert not diffs, "\n".join(diffs)
    # The pipeline reports the extractor's, the validator's and the classifier's issues.
    codes = {i.code for i in [*e.issues, *validate(e, pdf)]}
    if not isinstance(c, Classification):
        codes.add(c.code)
    assert spec.expected.issue_codes <= codes


def test_proforma_is_not_an_invoice() -> None:
    e = extract_rules(read_pdf(FIX / "proforma.pdf"))
    assert e.kind == "proforma"
    assert ("not_invoice", "fatal") in {(i.code, i.severity) for i in e.issues}
