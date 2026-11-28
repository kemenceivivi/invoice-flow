"""Duplicate detection: invoice number key and the differences worth a warning."""

from app.extraction.normalize.tax_ids import tax_key
from app.extraction.schema import InvoiceFields

_DIFF_FIELDS = (
    "buyer_tax_id",
    "currency",
    "due_date",
    "fulfillment_date",
    "gross_amount",
    "issue_date",
)


def invoice_number_key(raw: str) -> str:
    """Uppercase, without whitespace: ' nw-2026 / 0001 ' -> 'NW-2026/0001'."""
    return "".join(raw.split()).upper()


def _comparable(field: str, value: object) -> object:
    if field == "buyer_tax_id" and isinstance(value, str):
        key = tax_key(value)
        return key.key if key is not None else value
    return value


def diff(existing: InvoiceFields, new: InvoiceFields) -> list[str]:
    """Names of the compared fields that differ, alphabetically."""
    return [
        f
        for f in _DIFF_FIELDS
        if _comparable(f, getattr(existing, f)) != _comparable(f, getattr(new, f))
    ]
