"""Our own company, as given in the task."""

import re
import unicodedata
from dataclasses import dataclass
from typing import Literal

from app.extraction.normalize.tax_ids import TaxKey, find_tax_ids, tax_key
from app.extraction.schema import FieldName, InvoiceFields, Issue, issue

OWN_NAME = "Nordwind Solutions Kft."
OWN_ADDRESS = "Infopark sétány 7., 1117 Budapest"
OWN_TAX_ID = "26481937-2-43"
OWN_EU_VAT = "HU26481937"
OWN_TAX_KEY = "HU26481937"

_LEGAL_FORMS = re.compile(r"\b(?:kft|zrt|ltd|gmbh|sa|sarl|srl|sp z o o)\b")


def _normalize_name(name: str) -> str:
    folded = unicodedata.normalize("NFKD", name.casefold())
    text = "".join(c for c in folded if not unicodedata.combining(c))
    text = re.sub(r"[^\w\s]|_", " ", text)
    text = " ".join(text.split())
    return " ".join(_LEGAL_FORMS.sub(" ", text).split())


_OWN_NAME_KEY = _normalize_name(OWN_NAME)


def is_own_tax_key(k: TaxKey | None) -> bool:
    return k is not None and k.key == OWN_TAX_KEY


def is_own_name(name: str) -> bool:
    return _normalize_name(name) == _OWN_NAME_KEY


def own_company_mentioned(text: str) -> bool:
    """True if our tax id or our name appears anywhere in text."""
    if any(is_own_tax_key(tax_key(raw)) for raw in find_tax_ids(text)):
        return True
    return re.search(rf"\b{re.escape(_OWN_NAME_KEY)}\b", _normalize_name(text)) is not None


Direction = Literal["incoming", "outgoing"]


@dataclass(frozen=True)
class Classification:
    direction: Direction
    partner_name: str
    partner_tax_id: str
    partner_key: TaxKey


def _is_us(name: str | None, raw_tax_id: str | None) -> bool:
    """By tax id; by name only when our side carries no usable tax id."""
    key = tax_key(raw_tax_id) if raw_tax_id else None
    if key is not None:
        return is_own_tax_key(key)
    return name is not None and is_own_name(name)


def classify(fields: InvoiceFields, full_text: str) -> Classification | Issue:
    """Direction from which side we are on; the other side is the partner."""
    issuer_is_us = _is_us(fields.issuer_name, fields.issuer_tax_id)
    buyer_is_us = _is_us(fields.buyer_name, fields.buyer_tax_id)
    if issuer_is_us == buyer_is_us:
        if issuer_is_us or own_company_mentioned(full_text):
            return issue("own_company_role_unclear")
        return issue("own_company_missing")

    direction: Direction = "outgoing" if issuer_is_us else "incoming"
    name = fields.buyer_name if issuer_is_us else fields.issuer_name
    raw = fields.buyer_tax_id if issuer_is_us else fields.issuer_tax_id
    tax_field: FieldName = "buyer_tax_id" if issuer_is_us else "issuer_tax_id"
    key = tax_key(raw) if raw else None
    if raw is None or key is None:
        return issue("partner_tax_id_missing", tax_field)
    return Classification(direction, name or "", raw, key)
