"""Report figures: monthly series by due date and totals per partner."""

from collections import Counter, defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Literal

Direction = Literal["incoming", "outgoing"]


@dataclass(frozen=True)
class ReportRow:
    due_date: date
    direction: Direction
    partner_id: int
    partner_name: str
    gross_huf: int


@dataclass(frozen=True)
class MonthPoint:
    month: str  # YYYY-MM
    incoming: int
    outgoing: int


@dataclass(frozen=True)
class PartnerTotal:
    id: int
    name: str
    name_variants: list[str] = field(default_factory=list)
    incoming: int = 0
    outgoing: int = 0


def _month_index(d: date) -> int:
    return d.year * 12 + d.month - 1


def monthly_series(rows: Sequence[ReportRow]) -> list[MonthPoint]:
    """Every month from the earliest to the latest due date; empty months are 0."""
    if not rows:
        return []
    sums: dict[tuple[int, Direction], int] = defaultdict(int)
    for r in rows:
        sums[(_month_index(r.due_date), r.direction)] += r.gross_huf
    first = min(_month_index(r.due_date) for r in rows)
    last = max(_month_index(r.due_date) for r in rows)
    return [
        MonthPoint(
            f"{i // 12:04d}-{i % 12 + 1:02d}",
            sums.get((i, "incoming"), 0),
            sums.get((i, "outgoing"), 0),
        )
        for i in range(first, last + 1)
    ]


def _display_name(names: Counter[str]) -> str:
    """The most frequent variant; ties go to the smallest by code point."""
    return min(names, key=lambda n: (-names[n], n))


def partner_totals(rows: Sequence[ReportRow]) -> list[PartnerTotal]:
    """One entry per partner id, ordered by total descending, then by name."""
    names: dict[int, Counter[str]] = defaultdict(Counter)
    totals: dict[int, dict[Direction, int]] = defaultdict(lambda: {"incoming": 0, "outgoing": 0})
    for r in rows:
        names[r.partner_id][r.partner_name] += 1
        totals[r.partner_id][r.direction] += r.gross_huf
    result = [
        PartnerTotal(
            id=pid,
            name=_display_name(names[pid]),
            name_variants=sorted(names[pid]),
            incoming=totals[pid]["incoming"],
            outgoing=totals[pid]["outgoing"],
        )
        for pid in names
    ]
    return sorted(result, key=lambda p: (-(p.incoming + p.outgoing), p.name))
