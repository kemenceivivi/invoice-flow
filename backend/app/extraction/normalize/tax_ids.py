"""Tax ids (Hungarian, EU VAT and others) normalized into partner keys."""

import re
from dataclasses import dataclass
from typing import Literal

EU_PREFIXES: frozenset[str] = frozenset(
    "AT BE BG CY CZ DE DK EE EL ES FI FR HR HU IE IT LT LU LV MT NL PL PT RO SE SI SK XI".split()
)
_PREFIXES = EU_PREFIXES | {"GB"}

_HU_DOMESTIC = r"\d{8}-\d-\d{2}"
_PREFIXED = (
    r"(?:" + "|".join(sorted(_PREFIXES)) + r")\s?[0-9A-Z]{0,2}\d[\d .\-]{5,14}\d[0-9A-Z]{0,3}"
)
_UNPREFIXED = r"\d{2}-\d{7}|\d{3}-\d{3}-\d{2}-\d{2}|\d{3}-\d{2}-\d{2}-\d{3}"
_TAX_ID_RE = re.compile(
    rf"(?<![0-9A-Za-z])(?:{_HU_DOMESTIC}|{_PREFIXED}|{_UNPREFIXED})(?![0-9A-Za-z])"
)
_SEPARATORS = re.compile(r"[\s.\-]")


@dataclass(frozen=True)
class TaxKey:
    key: str
    country: str
    kind: Literal["hu", "eu_vat", "other"]


def _hu(digits8: str) -> TaxKey:
    return TaxKey(f"HU{digits8}", "HU", "hu")


def tax_key(raw: str, country_hint: str | None = None) -> TaxKey | None:
    """The partner key of one tax id; None if raw is not a tax id."""
    text = raw.strip().upper()
    if re.fullmatch(_HU_DOMESTIC, text):
        return _hu(text[:8])
    compact = _SEPARATORS.sub("", text)
    prefix, body = compact[:2], compact[2:]
    if prefix in _PREFIXES and prefix.isalpha():
        if prefix == "HU":
            return _hu(body) if re.fullmatch(r"\d{8}", body) else None
        digits = sum(c.isdigit() for c in body)
        if 8 <= len(body) <= 12 and digits >= 7 and body.isalnum():
            kind: Literal["eu_vat", "other"] = "eu_vat" if prefix in EU_PREFIXES else "other"
            return TaxKey(compact, prefix, kind)
        return None
    if not compact.isdigit() or len(compact) < 6:
        return None
    hint = (country_hint or "").strip().upper()
    if hint == "GR":
        hint = "EL"
    if hint == "HU":
        return _hu(compact[:8]) if len(compact) in (8, 11) else None
    if not hint:
        return TaxKey(compact, "", "other")
    return TaxKey(f"{hint}{compact}", hint, "eu_vat" if hint in EU_PREFIXES else "other")


def find_tax_ids(text: str) -> list[str]:
    """Raw tax id candidates in text order."""
    return [m.group(0) for m in _TAX_ID_RE.finditer(text) if tax_key(m.group(0)) is not None]
