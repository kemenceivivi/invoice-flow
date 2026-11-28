"""Field comparison for the fixture and reference tests (PLAN.md 6., "Hogyan mérjük")."""

from app.extraction.normalize.tax_ids import tax_key

NAME_FIELDS = frozenset({"issuer_name", "buyer_name"})
TAX_FIELDS = frozenset({"issuer_tax_id", "buyer_tax_id"})


def _name(value: object) -> str:
    return "".join(str(value).split()).casefold()


def same(field: str, got: object, expected: object) -> bool:
    """Invoice number and amounts exactly, names ignoring case and spaces, tax ids by key."""
    if got is None or expected is None:
        return got is None and expected is None
    if field in NAME_FIELDS:
        return _name(got) == _name(expected)
    if field in TAX_FIELDS:
        got_key, expected_key = tax_key(str(got)), tax_key(str(expected))
        return got_key is not None and expected_key is not None and got_key.key == expected_key.key
    return got == expected
