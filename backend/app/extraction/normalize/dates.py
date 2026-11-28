"""Date parsing for numeric formats and month names in seven languages."""

import re
import unicodedata
from collections import Counter
from collections.abc import Iterable
from datetime import date
from typing import Literal

DateOrder = Literal["DMY", "MDY", "YMD"]

_MONTH_NAMES: dict[int, tuple[str, ...]] = {
    1: ("január", "jan", "january", "januar", "jänner", "janvier", "janv", "enero", "ene",
        "gennaio", "gen", "styczeń", "stycznia", "sty"),
    2: ("február", "febr", "feb", "february", "februar", "février", "févr", "febrero",
        "febbraio", "luty", "lutego", "lut"),
    3: ("március", "márc", "march", "mar", "märz", "mär", "mrz", "mars", "marzo", "marzec",
        "marca"),
    4: ("április", "ápr", "april", "apr", "avril", "avr", "abril", "abr", "aprile",
        "kwiecień", "kwietnia", "kwi"),
    5: ("május", "máj", "may", "mai", "mayo", "maggio", "mag", "maj", "maja"),
    6: ("június", "jún", "june", "jun", "juni", "juin", "junio", "giugno", "giu", "czerwiec",
        "czerwca", "cze"),
    7: ("július", "júl", "july", "jul", "juli", "juillet", "juil", "julio", "luglio", "lug",
        "lipiec", "lipca", "lip"),
    8: ("augusztus", "aug", "august", "août", "agosto", "ago", "sierpień", "sierpnia", "sie"),
    9: ("szeptember", "szept", "september", "sept", "sep", "septembre", "septiembre",
        "setiembre", "settembre", "set", "wrzesień", "września", "wrz"),
    10: ("október", "okt", "october", "oct", "oktober", "octobre", "octubre", "ottobre",
         "ott", "październik", "października", "paź"),
    11: ("november", "nov", "novembre", "noviembre", "listopad", "listopada", "lis"),
    12: ("december", "dec", "dezember", "dez", "décembre", "déc", "diciembre", "dic",
         "dicembre", "grudzień", "grudnia", "gru"),
}  # fmt: skip


def _fold(word: str) -> str:
    decomposed = unicodedata.normalize("NFKD", word.lower().replace("ł", "l"))
    return "".join(c for c in decomposed if not unicodedata.combining(c))


_MONTHS: dict[str, int] = {}
for _month, _names in _MONTH_NAMES.items():
    for _name in _names:
        _MONTHS[_name] = _month
        _MONTHS[_fold(_name)] = _month
_MONTHS["maerz"] = 3

_MONTH = "(?:" + "|".join(sorted(map(re.escape, _MONTHS), key=len, reverse=True)) + r")\.?"
_SEP = r"[./\-]"

_YMD = rf"(?P<y>\d{{4}}){_SEP}\s?(?P<m>\d{{1,2}}){_SEP}\s?(?P<d>\d{{1,2}})\.?"
_AB_Y = rf"(?P<a>\d{{1,2}}){_SEP}\s?(?P<b>\d{{1,2}}){_SEP}\s?(?P<y>\d{{4}})"
_D_MON_Y = (
    rf"(?P<d>\d{{1,2}})(?:st|nd|rd|th|er|e)?\.?[\s\-/]*(?:de\s+)?(?P<mon>{_MONTH})"
    rf",?[\s\-/]*(?:de\s+)?(?P<y>\d{{4}})"
)
_MON_D_Y = rf"(?P<mon>{_MONTH})\s*(?P<d>\d{{1,2}})(?:st|nd|rd|th)?,?\s+(?P<y>\d{{4}})"
_Y_MON_D = rf"(?P<y>\d{{4}})\.?\s*(?P<mon>{_MONTH})\s*(?P<d>\d{{1,2}})\.?"

_PATTERNS = [
    re.compile(p, re.IGNORECASE) for p in (_YMD, _AB_Y, _D_MON_Y, _MON_D_Y, _Y_MON_D)
]
_FIND_RE = re.compile(
    r"(?<![\w.])(?:"
    + "|".join(re.sub(r"\(\?P<\w+>", "(?:", p) for p in (_Y_MON_D, _D_MON_Y, _MON_D_Y, _YMD, _AB_Y))
    + r")(?!\w)",
    re.IGNORECASE,
)


def _make(y: int, m: int, d: int) -> date | None:
    try:
        return date(y, m, d)
    except ValueError:
        return None


def _numeric_order(a: int, b: int) -> DateOrder | None:
    if a > 12 >= b:
        return "DMY"
    if b > 12 >= a:
        return "MDY"
    return None


def parse_date(raw: str, order: DateOrder | None) -> date | None:
    """Parse one date; None if invalid or if day and month cannot be told apart."""
    text = raw.strip()
    for pattern in _PATTERNS:
        m = pattern.fullmatch(text)
        if m is None:
            continue
        groups = m.groupdict()
        year = int(groups["y"])
        if groups.get("mon"):
            month = _MONTHS[_fold(groups["mon"].rstrip("."))]
            return _make(year, month, int(groups["d"]))
        if groups.get("a"):
            a, b = int(groups["a"]), int(groups["b"])
            resolved = order if order in ("DMY", "MDY") else _numeric_order(a, b)
            if resolved is None and a == b:
                resolved = "DMY"  # same date in both orders
            if resolved == "DMY":
                return _make(year, b, a)
            if resolved == "MDY":
                return _make(year, a, b)
            return None
        return _make(year, int(groups["m"]), int(groups["d"]))
    return None


def detect_date_order(tokens: Iterable[str]) -> DateOrder | None:
    """DMY or MDY from decisive numeric dates; YMD if only year-first dates occur."""
    votes: Counter[DateOrder] = Counter()
    for token in tokens:
        text = token.strip()
        if _PATTERNS[0].fullmatch(text):
            votes["YMD"] += 1
        elif m := _PATTERNS[1].fullmatch(text):
            vote = _numeric_order(int(m.group("a")), int(m.group("b")))
            if vote is not None:
                votes[vote] += 1
    if votes["DMY"] != votes["MDY"]:
        return "DMY" if votes["DMY"] > votes["MDY"] else "MDY"
    if votes["DMY"] == 0 and votes["YMD"] > 0:
        return "YMD"
    return None


def find_dates(text: str) -> list[str]:
    """Raw date-like fragments in text order."""
    return [m.group(0) for m in _FIND_RE.finditer(text)]
