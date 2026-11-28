"""Document list, detail and the original PDF."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Response, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import get_session_factory, get_settings, get_worker
from app.api.errors import ApiError
from app.api.schemas import DocumentDetail, DocumentRow, InvoiceOut, IssueOut, PartnerRef, PartyOut
from app.config import Settings
from app.db.models import Document, Invoice
from app.db.repositories import (
    delete_all,
    delete_document,
    get_document,
    list_documents,
    requeue,
)
from app.domain.company import Classification, classify
from app.extraction.schema import extraction_from_json
from app.processing.queue import Worker
from app.storage import pdf_path, remove_file

router = APIRouter()

_FROM_INVOICE = frozenset({"waiting_fx", "completed"})


def _iso(value: Any) -> str | None:
    return value.isoformat() if value is not None else None


def _from_invoice(inv: Invoice) -> InvoiceOut:
    return InvoiceOut(
        invoice_number=inv.invoice_number,
        issuer=PartyOut(name=inv.issuer_name, tax_id=inv.issuer_tax_id),
        buyer=PartyOut(name=inv.buyer_name, tax_id=inv.buyer_tax_id),
        issue_date=_iso(inv.issue_date),
        fulfillment_date=_iso(inv.fulfillment_date),
        due_date=_iso(inv.due_date),
        direction=inv.direction,
        partner=PartnerRef(id=inv.partner_id, name=inv.partner_name),
        currency=inv.currency,
        gross_amount=str(inv.gross_amount),
        fx_rate=str(inv.fx_rate) if inv.fx_rate is not None else None,
        fx_unit=inv.fx_unit,
        fx_date=_iso(inv.fx_date),
        gross_huf=inv.gross_huf,
    )


def _from_extraction(extraction: dict[str, Any] | None, inv: Invoice | None) -> InvoiceOut | None:
    """The values read from this file, without HUF (review, error, duplicate)."""
    if not extraction or not extraction.get("final"):
        return None
    f = extraction_from_json(extraction["final"]).to_fields()
    c = classify(f, "")
    partner: PartnerRef | None = None
    if inv is not None:
        partner = PartnerRef(id=inv.partner_id, name=inv.partner_name)
    elif isinstance(c, Classification):
        partner = PartnerRef(id=None, name=c.partner_name)
    return InvoiceOut(
        invoice_number=f.invoice_number,
        issuer=PartyOut(name=f.issuer_name, tax_id=f.issuer_tax_id),
        buyer=PartyOut(name=f.buyer_name, tax_id=f.buyer_tax_id),
        issue_date=_iso(f.issue_date),
        fulfillment_date=_iso(f.fulfillment_date),
        due_date=_iso(f.due_date),
        direction=c.direction if isinstance(c, Classification) else None,
        partner=partner,
        currency=f.currency,
        gross_amount=str(f.gross_amount) if f.gross_amount is not None else None,
    )


def _row(doc: Document, invoices: dict[int, Invoice], originals: dict[int, int]) -> DocumentRow:
    inv = invoices.get(doc.invoice_id) if doc.invoice_id is not None else None
    invoice: InvoiceOut | None
    if inv is not None and doc.status in _FROM_INVOICE:
        invoice = _from_invoice(inv)
    else:
        invoice = _from_extraction(doc.extraction, inv)
    duplicate_of = (
        originals.get(doc.invoice_id)
        if doc.status == "duplicate" and doc.invoice_id is not None
        else None
    )
    return DocumentRow(
        id=doc.id,
        filename=doc.filename,
        status=doc.status,
        retryable=doc.retryable,
        issues=[IssueOut(**i) for i in doc.issues],
        extraction_method=doc.extraction_method,
        created_at=doc.created_at,
        invoice=invoice,
        duplicate_of=duplicate_of,
    )


def _context(s: Session) -> tuple[dict[int, Invoice], dict[int, int]]:
    invoices = {i.id: i for i in s.scalars(select(Invoice))}
    originals = {
        invoice_id: doc_id
        for doc_id, invoice_id in s.execute(
            select(Document.id, Document.invoice_id).where(
                Document.invoice_id.is_not(None), Document.status != "duplicate"
            )
        )
        if invoice_id is not None
    }
    return invoices, originals


def _require(s: Session, doc_id: int) -> Document:
    doc = get_document(s, doc_id)
    if doc is None:
        raise ApiError(404, "not_found", "A dokumentum nem található.")
    return doc


@router.get("/documents")
def read_documents(
    sf: Annotated[sessionmaker[Session], Depends(get_session_factory)],
) -> list[DocumentRow]:
    with sf() as s:
        invoices, originals = _context(s)
        return [_row(d, invoices, originals) for d in list_documents(s)]


@router.get("/documents/{doc_id}")
def read_document(
    doc_id: int, sf: Annotated[sessionmaker[Session], Depends(get_session_factory)]
) -> DocumentDetail:
    with sf() as s:
        doc = _require(s, doc_id)
        invoices, originals = _context(s)
        row = _row(doc, invoices, originals)
        return DocumentDetail(**row.model_dump(), extraction=doc.extraction)


@router.get("/documents/{doc_id}/pdf")
def read_pdf_file(
    doc_id: int,
    sf: Annotated[sessionmaker[Session], Depends(get_session_factory)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> FileResponse:
    with sf() as s:
        doc = _require(s, doc_id)
        sha, filename = doc.sha256, doc.filename
    path = pdf_path(settings.files_dir, sha)
    if not path.exists():
        raise ApiError(404, "not_found", "A PDF-fájl nem található.")
    return FileResponse(
        path, media_type="application/pdf", filename=filename, content_disposition_type="inline"
    )


_BUSY = ("queued", "processing")


@router.post("/documents/{doc_id}/retry", status_code=status.HTTP_202_ACCEPTED)
def retry_document(
    doc_id: int,
    sf: Annotated[sessionmaker[Session], Depends(get_session_factory)],
    worker: Annotated[Worker, Depends(get_worker)],
) -> dict[str, str]:
    with sf.begin() as s:
        doc = _require(s, doc_id)
        if doc.status != "error" or not doc.retryable:
            raise ApiError(409, "not_retryable", "Ez a dokumentum nem próbálható újra.")
        requeue(doc)
    worker.wake()
    return {"status": "queued"}


@router.delete("/documents/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_document(
    doc_id: int,
    sf: Annotated[sessionmaker[Session], Depends(get_session_factory)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> Response:
    with sf.begin() as s:
        doc = _require(s, doc_id)
        if doc.status in _BUSY:
            raise ApiError(409, "busy", "Feldolgozás alatt álló dokumentum nem törölhető.")
        removed = delete_document(s, doc_id)
    for sha in removed:
        remove_file(settings.files_dir, sha)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/documents", status_code=status.HTTP_204_NO_CONTENT)
def remove_all_documents(
    sf: Annotated[sessionmaker[Session], Depends(get_session_factory)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> Response:
    with sf.begin() as s:
        if s.scalar(select(Document.id).where(Document.status.in_(_BUSY)).limit(1)) is not None:
            raise ApiError(409, "busy", "Feldolgozás közben nem lehet mindent törölni.")
        removed = delete_all(s)
    for sha in removed:
        remove_file(settings.files_dir, sha)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
