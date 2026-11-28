"""MNB rates: selection by fulfillment date, coverage and conversion to HUF."""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal


@dataclass(frozen=True)
class Rate:
    currency: str
    day: date
    rate: Decimal
    unit: int


@dataclass(frozen=True)
class DateRange:
    """A closed interval of days."""

    start: date
    end: date


_DAY = timedelta(days=1)


def merge_ranges(ranges: Iterable[DateRange]) -> list[DateRange]:
    """Merge overlapping and adjacent ranges, sorted by start."""
    merged: list[DateRange] = []
    for r in sorted(ranges, key=lambda r: (r.start, r.end)):
        if merged and r.start <= merged[-1].end + _DAY:
            last = merged[-1]
            merged[-1] = DateRange(last.start, max(last.end, r.end))
        else:
            merged.append(r)
    return merged


def missing_ranges(needed: DateRange, covered: Sequence[DateRange]) -> list[DateRange]:
    """The parts of needed that no covered range contains."""
    gaps: list[DateRange] = []
    cursor = needed.start
    for r in merge_ranges(covered):
        if r.end < cursor:
            continue
        if r.start > needed.end:
            break
        if r.start > cursor:
            gaps.append(DateRange(cursor, min(r.start - _DAY, needed.end)))
        cursor = max(cursor, r.end + _DAY)
        if cursor > needed.end:
            return gaps
    if cursor <= needed.end:
        gaps.append(DateRange(cursor, needed.end))
    return gaps


def _is_covered(day: date, covered: Sequence[DateRange]) -> bool:
    return any(r.start <= day <= r.end for r in covered)


def select_rate(
    target: date, rates: Mapping[date, Rate], covered: Sequence[DateRange]
) -> Rate | None:
    """The quote on target, else the last one before it; None across an uncovered day."""
    day = target
    while _is_covered(day, covered):
        if day in rates:
            return rates[day]
        day -= _DAY
    return None


def to_huf(amount: Decimal, rate: Decimal, unit: int) -> int:
    """Whole forints, half up (away from zero for negative amounts)."""
    return int((amount * rate / unit).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def coverage_end(today: date, has_today_quote: bool) -> date:
    """The last day a fetch can mark as covered: today only once today's quote exists."""
    return today if has_today_quote else today - _DAY
