import pytest

from app.domain.company import is_own_name, is_own_tax_key, own_company_mentioned
from app.extraction.normalize.tax_ids import TaxKey, find_tax_ids, tax_key


def test_hungarian_forms_share_one_key() -> None:
    expected = TaxKey("HU26481937", "HU", "hu")
    assert tax_key("26481937-2-43") == tax_key("HU26481937") == tax_key("HU 26481937") == expected


@pytest.mark.parametrize(
    "raw,hint,expected",
    [
        ("DE123456789", None, TaxKey("DE123456789", "DE", "eu_vat")),
        ("ATU12345678", None, TaxKey("ATU12345678", "AT", "eu_vat")),
        ("FR 12 345 678 901", None, TaxKey("FR12345678901", "FR", "eu_vat")),
        ("ESB12345678", None, TaxKey("ESB12345678", "ES", "eu_vat")),
        ("IT01234567890", None, TaxKey("IT01234567890", "IT", "eu_vat")),
        ("PL1234567890", None, TaxKey("PL1234567890", "PL", "eu_vat")),
        ("123-456-78-90", "PL", TaxKey("PL1234567890", "PL", "eu_vat")),
        ("GB123456789", None, TaxKey("GB123456789", "GB", "other")),
        ("12-3456789", None, TaxKey("123456789", "", "other")),
        ("12-3456789", "US", TaxKey("US123456789", "US", "other")),
        ("hello", None, None),
    ],
)
def test_tax_key(raw: str, hint: str | None, expected: TaxKey | None) -> None:
    assert tax_key(raw, hint) == expected


def test_find_tax_ids_in_text() -> None:
    text = "Adószám: 12345678-2-41  Közösségi adószám: HU12345678\nVAT: DE123456789, EIN 12-3456789"
    assert find_tax_ids(text) == ["12345678-2-41", "HU12345678", "DE123456789", "12-3456789"]


def test_own_company_recognition() -> None:
    assert is_own_tax_key(tax_key("HU26481937"))
    assert is_own_name("NORDWIND SOLUTIONS KFT.") and is_own_name("Nordwind Solutions Kft")
    assert not is_own_name("Nordwind Logistics Kft.")
    assert own_company_mentioned("Vevő: Nordwind Solutions Kft. Adószám: 26481937-2-43")
