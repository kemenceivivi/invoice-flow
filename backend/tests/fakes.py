"""Test doubles shared by the FX, worker and API tests."""

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from app.fx.mnb_client import MnbError
from app.fx.rates import DateRange, Rate


@dataclass(frozen=True)
class Call:
    currency: str
    start: date
    end: date
    ok: bool


@dataclass
class FakeMnb:
    """Answers get_rates from a dict and logs every call; the first fail_times calls fail."""

    table: dict[str, dict[date, Decimal]] = field(default_factory=dict)
    currencies: set[str] = field(default_factory=lambda: {"HUF", "EUR", "USD", "GBP", "PLN"})
    interval_start: date = date(1949, 1, 3)
    fail_times: int = 0
    calls: list[Call] = field(default_factory=list)

    def quotes(self, currency: str, quotes: dict[date, str]) -> None:
        self.table.setdefault(currency, {}).update({d: Decimal(v) for d, v in quotes.items()})

    def get_rates(self, currency: str, start: date, end: date) -> list[Rate]:
        if self.fail_times > 0:
            self.fail_times -= 1
            self.calls.append(Call(currency, start, end, False))
            raise MnbError("down")
        self.calls.append(Call(currency, start, end, True))
        return [
            Rate(currency, d, v, 1)
            for d, v in sorted(self.table.get(currency, {}).items())
            if start <= d <= end
        ]

    def get_currencies(self) -> set[str]:
        return set(self.currencies)

    def get_date_interval(self) -> DateRange:
        return DateRange(self.interval_start, date(2100, 1, 1))
