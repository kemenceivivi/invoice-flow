"""FX stage: convert every waiting invoice to HUF with batched MNB requests (ARCHITECTURE 4.)."""

import logging
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session, sessionmaker

from app.db.models import Document, Invoice, Partner
from app.db.repositories import (
    add_coverage,
    issue_json,
    load_coverage,
    load_rates,
    original_document,
    save_rates,
    waiting_fx_invoices,
)
from app.fx.mnb_client import MnbApi, MnbError
from app.fx.rates import DateRange, Rate, coverage_end, missing_ranges, select_rate, to_huf

log = logging.getLogger(__name__)

LOOKBACK_DAYS = 10
# id(client) -> (client, currencies); the client is kept so that its id cannot be reused.
_currency_cache: dict[int, tuple[MnbApi, set[str]]] = {}


@dataclass(frozen=True)
class _Pending:
    invoice_id: int
    currency: str
    fulfillment: date
    gross: Decimal


def _currencies(mnb: MnbApi) -> set[str]:
    """GetCurrencies once per process (per client)."""
    entry = _currency_cache.get(id(mnb))
    if entry is None or entry[0] is not mnb:
        entry = (mnb, mnb.get_currencies())
        _currency_cache[id(mnb)] = entry
    return entry[1]


def _set_issue(sf: sessionmaker[Session], invoice_ids: list[int], code: str | None) -> None:
    with sf.begin() as s:
        for invoice_id in invoice_ids:
            doc = original_document(s, invoice_id)
            if doc is not None:
                doc.issues = [issue_json(code)] if code else []


def _complete(sf: sessionmaker[Session], p: _Pending, rate: Rate) -> None:
    with sf.begin() as s:
        inv = s.get(Invoice, p.invoice_id)
        doc = original_document(s, p.invoice_id)
        if inv is None or doc is None or doc.status != "waiting_fx":
            return
        inv.fx_rate, inv.fx_unit, inv.fx_date = rate.rate, rate.unit, rate.day
        inv.gross_huf = to_huf(p.gross, rate.rate, rate.unit)
        doc.status, doc.issues = "completed", []


def _reject_currency(sf: sessionmaker[Session], invoice_ids: list[int]) -> None:
    """F10: the document becomes an error and its invoice row is removed."""
    with sf.begin() as s:
        for invoice_id in invoice_ids:
            doc = original_document(s, invoice_id)
            if doc is not None:
                doc.status, doc.retryable = "error", False
                doc.issues = [issue_json("unsupported_currency")]
            s.execute(
                update(Document).where(Document.invoice_id == invoice_id).values(invoice_id=None)
            )
            s.execute(delete(Invoice).where(Invoice.id == invoice_id))
        s.execute(delete(Partner).where(~Partner.id.in_(select(Invoice.partner_id))))


class _CurrencyFetcher:
    """Fetches the uncovered parts of a range and records coverage, for one currency."""

    def __init__(self, sf: sessionmaker[Session], mnb: MnbApi, currency: str, today: date):
        self.sf, self.mnb, self.currency, self.today = sf, mnb, currency, today

    def ensure(self, needed: DateRange) -> None:
        with self.sf() as s:
            covered = load_coverage(s, self.currency)
        for gap in missing_ranges(needed, covered):
            rates = self.mnb.get_rates(self.currency, gap.start, gap.end)
            has_today = any(r.day == self.today for r in rates)
            end = min(gap.end, coverage_end(self.today, has_today))
            with self.sf.begin() as s:
                save_rates(s, rates)
                if gap.start <= end:
                    add_coverage(s, self.currency, DateRange(gap.start, end))

    def select(self, day: date, lookback: int) -> Rate | None:
        with self.sf() as s:
            rates = load_rates(s, self.currency, day - timedelta(days=lookback), day)
            covered = load_coverage(s, self.currency)
        return select_rate(day, rates, covered)


def _convert_currency(
    sf: sessionmaker[Session], mnb: MnbApi, currency: str, items: list[_Pending], today: date
) -> None:
    due_now = [p for p in items if p.fulfillment <= today]
    future = [p.invoice_id for p in items if p.fulfillment > today]
    fetcher = _CurrencyFetcher(sf, mnb, currency, today)
    if due_now:
        start = min(p.fulfillment for p in due_now) - timedelta(days=LOOKBACK_DAYS)
        fetcher.ensure(DateRange(start, max(p.fulfillment for p in due_now)))
    floor: date | None = None
    for p in due_now:
        lookback = LOOKBACK_DAYS
        rate = fetcher.select(p.fulfillment, lookback)
        while rate is None and p.fulfillment < today:
            # No quote in the window although it is covered: widen it, down to the MNB start.
            if floor is None:
                floor = mnb.get_date_interval().start
            if p.fulfillment - timedelta(days=lookback) <= floor:
                break
            lookback *= 2
            start = max(p.fulfillment - timedelta(days=lookback), floor)
            fetcher.ensure(DateRange(start, p.fulfillment))
            rate = fetcher.select(p.fulfillment, lookback)
        if rate is not None:
            _complete(sf, p, rate)
        elif p.fulfillment >= today:
            future.append(p.invoice_id)
        else:
            _set_issue(sf, [p.invoice_id], "fx_unavailable")
    _set_issue(sf, future, "fx_future_date")


def run_fx_stage(session_factory: sessionmaker[Session], mnb: MnbApi, today: date) -> None:
    """One pass over all waiting_fx invoices."""
    with session_factory() as s:
        pending = [
            _Pending(i.id, i.currency, i.fulfillment_date, i.gross_amount)
            for i in waiting_fx_invoices(s)
            if i.fulfillment_date is not None
        ]
    by_currency: dict[str, list[_Pending]] = defaultdict(list)
    for p in pending:
        if p.currency == "HUF":
            _complete(session_factory, p, Rate("HUF", p.fulfillment, Decimal("1"), 1))
        else:
            by_currency[p.currency].append(p)
    if not by_currency:
        return
    try:
        known = _currencies(mnb)
    except MnbError as exc:
        log.warning("FX stage: currency list unavailable: %s", exc)
        _set_issue(session_factory, [p.invoice_id for ps in by_currency.values() for p in ps],
                   "fx_unavailable")  # fmt: skip
        return
    for currency, items in sorted(by_currency.items()):
        if currency not in known:
            _reject_currency(session_factory, [p.invoice_id for p in items])
            continue
        try:
            _convert_currency(session_factory, mnb, currency, items, today)
        except MnbError as exc:
            log.warning("FX stage: %s rates unavailable: %s", currency, exc)
            _set_issue(session_factory, [p.invoice_id for p in items], "fx_unavailable")
