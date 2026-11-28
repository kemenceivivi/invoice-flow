from datetime import date
from decimal import Decimal

import pytest

from app.fx.rates import (
    DateRange,
    Rate,
    coverage_end,
    merge_ranges,
    missing_ranges,
    select_rate,
    to_huf,
)

D = date


def R(day: date, rate: str, unit: int = 1) -> Rate:
    return Rate("EUR", day, Decimal(rate), unit)


FRI, SAT, SUN, MON = D(2026, 3, 13), D(2026, 3, 14), D(2026, 3, 15), D(2026, 3, 16)
RATES = {FRI: R(FRI, "390.10"), MON: R(MON, "391.00")}
COVERED = [DateRange(D(2026, 3, 1), D(2026, 3, 20))]


def test_quote_on_the_day() -> None:
    assert select_rate(MON, RATES, COVERED) == RATES[MON]


def test_weekend_uses_previous_quote() -> None:
    assert select_rate(SAT, RATES, COVERED) == RATES[FRI]
    assert select_rate(SUN, RATES, COVERED) == RATES[FRI]


def test_holiday_uses_previous_quote() -> None:
    rates = {D(2025, 12, 31): R(D(2025, 12, 31), "385.00")}
    selected = select_rate(D(2026, 1, 1), rates, [DateRange(D(2025, 12, 20), D(2026, 1, 1))])
    assert selected is not None and selected.day == D(2025, 12, 31)


def test_uncovered_gap_gives_none() -> None:
    assert select_rate(SAT, RATES, [DateRange(D(2026, 3, 1), FRI)]) is None


def test_missing_and_merge() -> None:
    covered = merge_ranges(
        [DateRange(D(2026, 3, 1), D(2026, 3, 5)), DateRange(D(2026, 3, 6), D(2026, 3, 10))]
    )
    assert covered == [DateRange(D(2026, 3, 1), D(2026, 3, 10))]
    assert missing_ranges(DateRange(D(2026, 2, 25), D(2026, 3, 12)), covered) == [
        DateRange(D(2026, 2, 25), D(2026, 2, 28)),
        DateRange(D(2026, 3, 11), D(2026, 3, 12)),
    ]
    assert missing_ranges(DateRange(D(2026, 3, 2), D(2026, 3, 4)), covered) == []


@pytest.mark.parametrize(
    "amount,rate,unit,expected",
    [
        ("100.00", "390.105", 1, 39011),
        ("1.00", "390.50", 1, 391),
        ("1.00", "390.49", 1, 390),
        ("1000", "245.12", 100, 2451),
        ("-1.00", "390.50", 1, -391),
    ],
)
def test_to_huf_rounds_half_up_per_invoice(
    amount: str, rate: str, unit: int, expected: int
) -> None:
    assert to_huf(Decimal(amount), Decimal(rate), unit) == expected


def test_coverage_end() -> None:
    assert coverage_end(MON, has_today_quote=False) == SUN
    assert coverage_end(MON, has_today_quote=True) == MON
