"""Locale-independent amount parsing."""

import re
from collections import Counter
from collections.abc import Iterable
from decimal import Decimal, InvalidOperation
from typing import Literal

NumberStyle = Literal["comma_decimal", "dot_decimal"]

_SPACES = " \u00a0\u202f\u2009"
_MINUS = "-\u2212"
_MINUS_CLASS = r"\-\u2212"
_GROUP = rf"[{_SPACES}.,']"
_NUM = rf"(?:\d{{1,3}}(?:{_GROUP}\d{{3}})+|\d+)(?:[.,]\d+)?"

# A number with an optional sign or parentheses; never part of a date, id, longer number
# or percentage.
_AMOUNT_RE = re.compile(
    rf"(?<![\w.,/{_MINUS_CLASS}])(?P<open>\()?(?P<sign>[{_MINUS_CLASS}])?{_NUM}"
    rf"(?![\d/]|[.,{_MINUS_CLASS}]\d|\s?%)(?(open)\)|(?:-(?!\w))?)"
)

_CURRENCY = r"(?:[^\W\d_]{1,3}\$|[^\W\d_]{1,6}\.?|[€$£¥])"
_PARSE_RE = re.compile(
    rf"\s*(?P<open>\()?\s*(?P<s1>[+{_MINUS_CLASS}])?\s*(?:{_CURRENCY}\s*)?(?P<s2>[{_MINUS_CLASS}])?\s*"
    rf"(?P<num>\d(?:[\d.,'{_SPACES}]*\d)?)\s*(?:{_CURRENCY})?\s*(?P<s3>-)?\s*(?P<close>\))?\s*"
)


def _decisive_style(num: str) -> NumberStyle | None:
    """The style a single number proves on its own, if any."""
    if "." in num and "," in num:
        return "comma_decimal" if num.rfind(",") > num.rfind(".") else "dot_decimal"
    for sep, style in ((",", "comma_decimal"), (".", "dot_decimal")):
        if num.count(sep) == 1:
            after = num.rsplit(sep, 1)[1]
            if len(after) != 3:
                return style  # type: ignore[return-value]
    return None


def _decimal_separator(num: str, style: NumberStyle | None) -> str | None:
    if "." in num and "," in num:
        return "," if num.rfind(",") > num.rfind(".") else "."
    for sep in (",", "."):
        if num.count(sep) == 1:
            head, after = num.rsplit(sep, 1)
            if len(after) != 3 or head.strip(_SPACES) == "0":
                return sep
            preferred = {"comma_decimal": ",", "dot_decimal": "."}.get(style or "")
            return sep if preferred == sep else None
    return None


def _to_decimal(num: str, style: NumberStyle | None) -> Decimal | None:
    dec_sep = _decimal_separator(num, style)
    if dec_sep is not None:
        integer, _, fraction = num.rpartition(dec_sep)
    else:
        integer, fraction = num, ""
    groups = re.split(rf"[{_SPACES}.,']", integer)
    if len(groups) > 1 and (
        not 1 <= len(groups[0]) <= 3 or any(len(g) != 3 for g in groups[1:])
    ):
        return None
    digits = "".join(groups)
    if not digits.isdigit() or (fraction and not fraction.isdigit()):
        return None
    try:
        return Decimal(f"{digits}.{fraction}" if fraction else digits)
    except InvalidOperation:
        return None


def parse_amount(raw: str, style: NumberStyle | None) -> Decimal | None:
    """Parse an amount such as '1 234,56 €' or '(250.00)'; None if it is not one."""
    m = _PARSE_RE.fullmatch(raw)
    if m is None or bool(m.group("open")) != bool(m.group("close")):
        return None
    value = _to_decimal(m.group("num"), style)
    if value is None:
        return None
    signs = [m.group(g) for g in ("s1", "s2", "s3")]
    negative = bool(m.group("open")) or any(s and s in _MINUS for s in signs)
    return -value if negative else value


def detect_number_style(tokens: Iterable[str]) -> NumberStyle | None:
    """The style most decisive numbers use; None without a decisive majority."""
    votes: Counter[NumberStyle] = Counter()
    for token in tokens:
        m = _PARSE_RE.fullmatch(token)
        style = _decisive_style(m.group("num")) if m else None
        if style is not None:
            votes[style] += 1
    if votes["comma_decimal"] == votes["dot_decimal"]:
        return None
    return "comma_decimal" if votes["comma_decimal"] > votes["dot_decimal"] else "dot_decimal"


def find_amounts(text: str) -> list[str]:
    """Raw amount-like fragments in text order."""
    return [m.group(0) for m in _AMOUNT_RE.finditer(text)]
