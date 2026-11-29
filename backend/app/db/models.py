"""SQLite schema (ARCHITECTURE.md 3.). Money is TEXT, dates are ISO TEXT."""

from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any, Literal, get_args

from sqlalchemy import (
    JSON,
    CheckConstraint,
    Dialect,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import TypeDecorator

DocumentStatus = Literal[
    "queued", "processing", "review", "waiting_fx", "completed", "duplicate", "error"
]
DOCUMENT_STATUSES: tuple[str, ...] = get_args(DocumentStatus)
Direction = Literal["incoming", "outgoing"]


def now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class DecimalText(TypeDecorator[Decimal]):
    """Decimal stored as its exact string form."""

    impl = String
    cache_ok = True

    def process_bind_param(self, value: Decimal | None, dialect: Dialect) -> str | None:
        return None if value is None else str(value)

    def process_result_value(self, value: Any, dialect: Dialect) -> Decimal | None:
        return None if value is None else Decimal(value)


class DateText(TypeDecorator[date]):
    """date stored as ISO YYYY-MM-DD."""

    impl = String
    cache_ok = True

    def process_bind_param(self, value: date | None, dialect: Dialect) -> str | None:
        return None if value is None else value.isoformat()

    def process_result_value(self, value: Any, dialect: Dialect) -> date | None:
        return None if value is None else date.fromisoformat(value)


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class Base(DeclarativeBase):
    pass


class Partner(Base):
    __tablename__ = "partners"

    id: Mapped[int] = mapped_column(primary_key=True)
    tax_key: Mapped[str] = mapped_column(unique=True)
    country: Mapped[str]
    tax_kind: Mapped[str]


class Invoice(Base):
    __tablename__ = "invoices"
    __table_args__ = (
        UniqueConstraint("issuer_tax_key", "invoice_number_key", name="uq_invoice_issuer_number"),
        CheckConstraint(_in("direction", ("incoming", "outgoing")), name="ck_invoice_direction"),
        Index("ix_invoices_due_date", "due_date"),
        Index("ix_invoices_partner_id", "partner_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    invoice_number: Mapped[str]
    invoice_number_key: Mapped[str]
    issuer_name: Mapped[str | None]
    issuer_tax_id: Mapped[str | None]
    issuer_tax_key: Mapped[str | None]
    buyer_name: Mapped[str | None]
    buyer_tax_id: Mapped[str | None]
    buyer_tax_key: Mapped[str | None]
    issue_date: Mapped[date | None] = mapped_column(DateText)
    fulfillment_date: Mapped[date | None] = mapped_column(DateText)
    due_date: Mapped[date | None] = mapped_column(DateText)
    currency: Mapped[str]
    gross_amount: Mapped[Decimal] = mapped_column(DecimalText)
    direction: Mapped[str]
    partner_id: Mapped[int] = mapped_column(ForeignKey("partners.id"))
    partner_name: Mapped[str]
    fx_rate: Mapped[Decimal | None] = mapped_column(DecimalText)
    fx_unit: Mapped[int | None]
    fx_date: Mapped[date | None] = mapped_column(DateText)
    gross_huf: Mapped[int | None]


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (CheckConstraint(_in("status", DOCUMENT_STATUSES), name="ck_document_status"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    sha256: Mapped[str] = mapped_column(unique=True)
    filename: Mapped[str]
    size_bytes: Mapped[int]
    batch_id: Mapped[str]
    status: Mapped[str] = mapped_column(default="queued")
    retryable: Mapped[bool] = mapped_column(default=False)
    issues: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    extraction: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    extraction_method: Mapped[str | None]
    processor_version: Mapped[str | None]
    attempts: Mapped[int] = mapped_column(default=0)
    invoice_id: Mapped[int | None] = mapped_column(ForeignKey("invoices.id"))
    created_at: Mapped[str] = mapped_column(default=now_iso)
    updated_at: Mapped[str] = mapped_column(default=now_iso, onupdate=now_iso)


class ExchangeRate(Base):
    __tablename__ = "exchange_rates"

    currency: Mapped[str] = mapped_column(primary_key=True)
    date: Mapped[date] = mapped_column(DateText, primary_key=True)
    rate: Mapped[Decimal] = mapped_column(DecimalText)
    unit: Mapped[int]


class RateCoverage(Base):
    __tablename__ = "rate_coverage"

    id: Mapped[int] = mapped_column(primary_key=True)
    currency: Mapped[str] = mapped_column(index=True)
    start_date: Mapped[date] = mapped_column(DateText)
    end_date: Mapped[date] = mapped_column(DateText)


class LlmUsage(Base):
    """Requests sent to the LLM per UTC day; not tied to documents, so a delete keeps it."""

    __tablename__ = "llm_usage"

    day: Mapped[str] = mapped_column(primary_key=True)
    calls: Mapped[int]


class LlmResult(Base):
    __tablename__ = "llm_results"

    sha256: Mapped[str] = mapped_column(primary_key=True)
    model: Mapped[str] = mapped_column(primary_key=True)
    schema_version: Mapped[str] = mapped_column(primary_key=True)
    response: Mapped[dict[str, Any]] = mapped_column(JSON)
    created_at: Mapped[str] = mapped_column(default=now_iso)
