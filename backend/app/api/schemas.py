"""API response models (ARCHITECTURE.md 5.). Original-currency money is a string."""

from typing import Any

from pydantic import BaseModel


class ErrorBody(BaseModel):
    code: str
    message: str


class ErrorOut(BaseModel):
    error: ErrorBody


class IssueOut(BaseModel):
    code: str
    message: str
    field: str | None = None


class PartyOut(BaseModel):
    name: str | None
    tax_id: str | None


class PartnerRef(BaseModel):
    id: int | None
    name: str


class InvoiceOut(BaseModel):
    invoice_number: str | None
    issuer: PartyOut
    buyer: PartyOut
    issue_date: str | None
    fulfillment_date: str | None
    due_date: str | None
    direction: str | None
    partner: PartnerRef | None
    currency: str | None
    gross_amount: str | None
    fx_rate: str | None = None
    fx_unit: int | None = None
    fx_date: str | None = None
    gross_huf: int | None = None


class DocumentRow(BaseModel):
    id: int
    filename: str
    status: str
    retryable: bool
    issues: list[IssueOut]
    extraction_method: str | None
    created_at: str
    invoice: InvoiceOut | None = None
    duplicate_of: int | None = None


class DocumentDetail(DocumentRow):
    extraction: dict[str, Any] | None = None


class UploadFileResult(BaseModel):
    filename: str
    document_id: int | None
    outcome: str
    status: str | None
    error: ErrorBody | None = None


class UploadResponse(BaseModel):
    batch_id: str
    files: list[UploadFileResult]


class MonthOut(BaseModel):
    month: str
    incoming: int
    outgoing: int


class PartnerOut(BaseModel):
    id: int
    name: str
    name_variants: list[str]
    incoming: int
    outgoing: int


class ExcludedOut(BaseModel):
    review: int
    waiting_fx: int
    error: int


class ReportOut(BaseModel):
    months: list[MonthOut]
    partners: list[PartnerOut]
    excluded: ExcludedOut


class SettingsOut(BaseModel):
    llm_enabled: bool
    llm_model: str
