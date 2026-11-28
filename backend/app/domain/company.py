"""Our own company, as given in the task."""

import re
import unicodedata

from app.extraction.normalize.tax_ids import TaxKey, find_tax_ids, tax_key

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
