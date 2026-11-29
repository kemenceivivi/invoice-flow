"""Queries and updates; every function works inside the caller's transaction."""

from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import date
from decimal import Decimal
from typing import Any, Literal

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import (
    Direction,
    Document,
    ExchangeRate,
    Invoice,
    LlmResult,
    LlmUsage,
    Partner,
    RateCoverage,
    now_iso,
)
from app.domain.dedup import invoice_number_key
from app.extraction.normalize.tax_ids import TaxKey, tax_key
from app.extraction.schema import FieldName, issue
from app.fx.rates import DateRange, Rate, merge_ranges
from app.report.aggregate import ReportRow

UploadOutcome = Literal["accepted", "requeued", "already_uploaded"]


class DuplicateInvoiceError(Exception):
    def __init__(self, existing: Invoice) -> None:
        super().__init__(f"invoice {existing.id} already exists")
        self.existing = existing


def issue_json(
    code: str, field: FieldName | None = None, message: str | None = None
) -> dict[str, Any]:
    i = issue(code, field, message)
    d: dict[str, Any] = {"code": i.code, "message": i.message}
    if i.field is not None:
        d["field"] = i.field
    return d


# --- documents ------------------------------------------------------------------------------


def register_upload(
    s: Session, sha256: str, filename: str, size: int, batch_id: str
) -> tuple[Document, UploadOutcome]:
    existing = s.scalar(select(Document).where(Document.sha256 == sha256))
    if existing is None:
        doc = Document(
            sha256=sha256, filename=filename, size_bytes=size, batch_id=batch_id, attempts=1
        )
        try:
            with s.begin_nested():
                s.add(doc)
        except IntegrityError:
            # Another request registered the same file meanwhile.
            existing = s.scalars(select(Document).where(Document.sha256 == sha256)).one()
            return existing, "already_uploaded"
        return doc, "accepted"
    if existing.status == "error" and existing.retryable:
        requeue(existing)
        return existing, "requeued"
    return existing, "already_uploaded"


def requeue(doc: Document) -> None:
    doc.status, doc.retryable, doc.issues = "queued", False, []
    doc.attempts += 1


def claim_queued(s: Session, limit: int) -> list[int]:
    """Move up to limit queued documents to processing; only one caller wins each."""
    claimed: list[int] = []
    candidates = s.scalars(
        select(Document.id).where(Document.status == "queued").order_by(Document.id)
    ).all()
    for doc_id in candidates:
        if len(claimed) >= limit:
            break
        result = s.execute(
            update(Document)
            .where(Document.id == doc_id, Document.status == "queued")
            .values(status="processing", updated_at=now_iso())
        )
        if result.rowcount == 1:  # type: ignore[attr-defined]
            claimed.append(doc_id)
    return claimed


def get_document(s: Session, doc_id: int) -> Document | None:
    return s.get(Document, doc_id)


def list_documents(s: Session) -> list[Document]:
    return list(s.scalars(select(Document).order_by(Document.id)))


def mark_interrupted(s: Session) -> int:
    """Documents left in processing (a restart) become retryable errors."""
    docs = s.scalars(select(Document).where(Document.status == "processing")).all()
    for d in docs:
        d.status, d.retryable, d.issues = "error", True, [issue_json("interrupted")]
    return len(docs)


# --- partners and invoices ------------------------------------------------------------------


def get_or_create_partner(s: Session, key: TaxKey) -> Partner:
    partner = s.scalar(select(Partner).where(Partner.tax_key == key.key))
    if partner is not None:
        return partner
    partner = Partner(tax_key=key.key, country=key.country, tax_kind=key.kind)
    try:
        with s.begin_nested():
            s.add(partner)
    except IntegrityError:
        return s.scalars(select(Partner).where(Partner.tax_key == key.key)).one()
    return partner


@dataclass(frozen=True)
class NewInvoice:
    """The invoices columns without id and fx_*; the key columns are derived on insert.

    issuer_tax_key / buyer_tax_key override the derived key when the tax id is missing
    (our own company recognised by name).
    """

    invoice_number: str
    issuer_name: str | None
    issuer_tax_id: str | None
    buyer_name: str | None
    buyer_tax_id: str | None
    issue_date: date | None
    fulfillment_date: date | None
    due_date: date | None
    currency: str
    gross_amount: Decimal
    direction: Direction
    partner_id: int
    partner_name: str
    issuer_tax_key: str | None = None
    buyer_tax_key: str | None = None


def _key(raw: str | None, override: str | None) -> str | None:
    k = tax_key(raw) if raw else None
    return k.key if k is not None else override


def insert_invoice(s: Session, data: NewInvoice) -> Invoice:
    """Insert, or raise DuplicateInvoiceError with the invoice holding the same key."""
    values = asdict(data)
    values["issuer_tax_key"] = _key(data.issuer_tax_id, data.issuer_tax_key)
    values["buyer_tax_key"] = _key(data.buyer_tax_id, data.buyer_tax_key)
    values["invoice_number_key"] = invoice_number_key(data.invoice_number)
    invoice = Invoice(**values)
    try:
        with s.begin_nested():
            s.add(invoice)
    except IntegrityError:
        existing = s.scalars(
            select(Invoice).where(
                Invoice.issuer_tax_key == values["issuer_tax_key"],
                Invoice.invoice_number_key == values["invoice_number_key"],
            )
        ).one()
        raise DuplicateInvoiceError(existing) from None
    return invoice


def waiting_fx_invoices(s: Session) -> list[Invoice]:
    """Invoices whose original document waits for an exchange rate."""
    return list(
        s.scalars(
            select(Invoice)
            .join(Document, Document.invoice_id == Invoice.id)
            .where(Document.status == "waiting_fx")
            .order_by(Invoice.id)
        )
    )


def original_document(s: Session, invoice_id: int) -> Document | None:
    return s.scalar(
        select(Document).where(Document.invoice_id == invoice_id, Document.status != "duplicate")
    )


# --- exchange rates -------------------------------------------------------------------------


def load_rates(s: Session, currency: str, start: date, end: date) -> dict[date, Rate]:
    rows = s.scalars(
        select(ExchangeRate).where(
            ExchangeRate.currency == currency, ExchangeRate.date >= start, ExchangeRate.date <= end
        )
    )
    return {r.date: Rate(r.currency, r.date, r.rate, r.unit) for r in rows}


def save_rates(s: Session, rates: Sequence[Rate]) -> None:
    if not rates:
        return
    s.execute(
        sqlite_insert(ExchangeRate)
        .values(
            [
                {"currency": r.currency, "date": r.day, "rate": r.rate, "unit": r.unit}
                for r in rates
            ]
        )
        .on_conflict_do_nothing()
    )


def load_coverage(s: Session, currency: str) -> list[DateRange]:
    rows = s.scalars(select(RateCoverage).where(RateCoverage.currency == currency))
    return merge_ranges(DateRange(r.start_date, r.end_date) for r in rows)


def add_coverage(s: Session, currency: str, r: DateRange) -> None:
    merged = merge_ranges([*load_coverage(s, currency), r])
    s.execute(delete(RateCoverage).where(RateCoverage.currency == currency))
    s.add_all(
        RateCoverage(currency=currency, start_date=m.start, end_date=m.end) for m in merged
    )
    s.flush()


# --- LLM cache ------------------------------------------------------------------------------


def llm_cache_get(
    s: Session, sha256: str, model: str, schema_version: str
) -> dict[str, Any] | None:
    row = s.get(LlmResult, (sha256, model, schema_version))
    return row.response if row is not None else None


def llm_cache_put(
    s: Session, sha256: str, model: str, schema_version: str, response: dict[str, Any]
) -> None:
    s.execute(
        sqlite_insert(LlmResult)
        .values(
            sha256=sha256,
            model=model,
            schema_version=schema_version,
            response=response,
            created_at=now_iso(),
        )
        .on_conflict_do_nothing()
    )


def llm_usage_acquire(s: Session, day: str, limit: int) -> bool:
    """Count one request if the day's limit allows it; a single statement, so it is atomic."""
    if limit <= 0:
        return False
    granted = s.execute(
        sqlite_insert(LlmUsage)
        .values(day=day, calls=1)
        .on_conflict_do_update(
            index_elements=[LlmUsage.day],
            set_={"calls": LlmUsage.calls + 1},
            where=LlmUsage.calls < limit,
        )
        .returning(LlmUsage.calls)
    ).scalar_one_or_none()
    return granted is not None


# --- report ---------------------------------------------------------------------------------


def report_rows(s: Session) -> list[ReportRow]:
    rows = s.execute(
        select(Invoice)
        .join(Document, Document.invoice_id == Invoice.id)
        .where(Document.status == "completed")
    ).scalars()
    result: list[ReportRow] = []
    for i in rows:
        if i.due_date is None or i.gross_huf is None:
            continue
        direction: Direction = "outgoing" if i.direction == "outgoing" else "incoming"
        result.append(ReportRow(i.due_date, direction, i.partner_id, i.partner_name, i.gross_huf))
    return result


def excluded_counts(s: Session) -> dict[str, int]:
    counts: dict[str, int] = {
        status: n
        for status, n in s.execute(
            select(Document.status, func.count())
            .where(Document.status.in_(("review", "waiting_fx", "error")))
            .group_by(Document.status)
        )
    }
    return {status: counts.get(status, 0) for status in ("review", "waiting_fx", "error")}


# --- deletion -------------------------------------------------------------------------------


def _delete_orphan_partners(s: Session) -> None:
    s.execute(delete(Partner).where(~Partner.id.in_(select(Invoice.partner_id))))


def delete_document(s: Session, doc_id: int) -> list[str]:
    """Delete one document; an original takes its invoice and duplicates along.

    Returns the sha256 of every deleted document, for removing the files after commit.
    """
    doc = s.get(Document, doc_id)
    if doc is None:
        return []
    if doc.invoice_id is None or doc.status == "duplicate":
        s.delete(doc)
        s.flush()
        return [doc.sha256]
    invoice_id = doc.invoice_id
    docs = s.scalars(select(Document).where(Document.invoice_id == invoice_id)).all()
    shas = [d.sha256 for d in docs]
    for d in docs:
        s.delete(d)
    s.flush()
    s.execute(delete(Invoice).where(Invoice.id == invoice_id))
    _delete_orphan_partners(s)
    return shas


def delete_all(s: Session) -> list[str]:
    shas = list(s.scalars(select(Document.sha256)))
    s.execute(delete(Document))
    s.execute(delete(Invoice))
    s.execute(delete(Partner))
    return shas
