"""Currency symbols and codes to ISO 4217."""

import re

ISO_CURRENCIES: frozenset[str] = frozenset(
    {
        "HUF", "EUR", "USD", "GBP", "PLN", "CHF", "CZK", "RON", "SEK", "NOK", "DKK", "JPY",
        "CAD", "AUD", "BGN", "CNY", "TRY", "RSD", "UAH", "NZD", "SGD", "HKD", "INR", "ISK",
        "MXN", "BRL", "ZAR", "ILS", "KRW",
    }
)  # fmt: skip

# Symbols and words, matched case-insensitively after stripping a trailing dot.
_SYMBOLS: dict[str, str] = {
    "ft": "HUF",
    "forint": "HUF",
    "€": "EUR",
    "euro": "EUR",
    "$": "USD",
    "us$": "USD",
    "£": "GBP",
    "zł": "PLN",
    "zl": "PLN",
    "kč": "CZK",
    "a$": "AUD",
    "au$": "AUD",
    "c$": "CAD",
    "ca$": "CAD",
    "sfr": "CHF",
    "fr": "CHF",
}

_SYMBOL_TOKENS = r"US\$|AU\$|A\$|CA\$|C\$|[€$£]"
_WORD_TOKENS = r"Ft|FT|zł|Kč|SFr|[Ee]uro|EURO|[Ff]orint|" + "|".join(sorted(ISO_CURRENCIES))
_CURRENCY_RE = re.compile(rf"(?<![A-Za-z])(?:{_SYMBOL_TOKENS})|\b(?:{_WORD_TOKENS})\b")


def parse_currency(raw: str) -> str | None:
    """Map a currency symbol, word or code to its ISO 4217 code."""
    token = raw.strip()
    if token in ISO_CURRENCIES:
        return token
    return _SYMBOLS.get(token.rstrip(".").lower())


def find_currencies(text: str) -> list[str]:
    """Raw currency tokens in text order."""
    return [m.group(0) for m in _CURRENCY_RE.finditer(text)]
