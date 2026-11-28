from datetime import date

from app.report.aggregate import (
    Direction,
    MonthPoint,
    PartnerTotal,
    ReportRow,
    monthly_series,
    partner_totals,
)


def row(due: str, direction: Direction, pid: int, name: str, huf: int) -> ReportRow:
    return ReportRow(date.fromisoformat(due), direction, pid, name, huf)


ROWS = [
    row("2026-01-20", "incoming", 1, "Alfa Kft.", 100_000),
    row("2026-01-31", "outgoing", 2, "Beta GmbH", 50_000),
    row("2026-04-02", "incoming", 1, "ALFA KFT.", 25_000),
    row("2026-04-15", "incoming", 1, "Alfa Kft.", 5_000),
]


def test_monthly_series_is_continuous_with_zero_months() -> None:
    assert monthly_series(ROWS) == [
        MonthPoint("2026-01", 100_000, 50_000),
        MonthPoint("2026-02", 0, 0),
        MonthPoint("2026-03", 0, 0),
        MonthPoint("2026-04", 30_000, 0),
    ]


def test_series_crosses_year_boundary() -> None:
    s = monthly_series(
        [row("2025-12-01", "incoming", 1, "A", 1), row("2026-01-01", "incoming", 1, "A", 1)]
    )
    assert [p.month for p in s] == ["2025-12", "2026-01"]


def test_empty_input() -> None:
    assert monthly_series([]) == [] and partner_totals([]) == []


def test_partner_totals_merge_by_id_with_zero_missing_direction() -> None:
    assert partner_totals(ROWS) == [
        PartnerTotal(1, "Alfa Kft.", ["ALFA KFT.", "Alfa Kft."], 130_000, 0),
        PartnerTotal(2, "Beta GmbH", ["Beta GmbH"], 0, 50_000),
    ]


def test_name_tie_is_deterministic() -> None:
    rows = [
        row("2026-01-01", "incoming", 1, "b Kft", 1),
        row("2026-01-02", "incoming", 1, "B Kft", 1),
    ]
    assert partner_totals(rows)[0].name == "B Kft"


def test_negative_credit_note_reduces_total() -> None:
    series = monthly_series(
        [row("2026-01-01", "incoming", 1, "A", 100), row("2026-01-05", "incoming", 1, "A", -40)]
    )
    assert series[0].incoming == 60
