"""One document: read -> extract -> check -> decide -> store (ARCHITECTURE.md 1. and 4.)."""

import logging
from collections.abc import Callable
from dataclasses import dataclass, replace
from decimal import Decimal
from pathlib import Path
from typing import Any, cast

from sqlalchemy.orm import Session, sessionmaker

from app.db.models import Document, Invoice
from app.db.repositories import (
    DuplicateInvoiceError,
    NewInvoice,
    get_document,
    get_or_create_partner,
    insert_invoice,
    issue_json,
)
from app.domain.company import OWN_TAX_KEY, Classification, classify
from app.domain.dedup import diff
from app.extraction.rules import extract_rules
from app.extraction.schema import (
    PROCESSOR_VERSION,
    Extraction,
    FieldName,
    InvoiceFields,
    Issue,
    extraction_to_json,
)
from app.extraction.validate import validate
from app.pdf.text import PdfReadError, PdfText, read_pdf
from app.storage import pdf_path

log = logging.getLogger(__name__)


class LlmUnavailable(Exception):
    """The LLM could not be reached (timeout, 429/5xx after a retry)."""


class LlmLimitReached(LlmUnavailable):
    """The daily call limit is used up; no request was sent."""


class LlmInvalidResponse(Exception):
    """The LLM answered, but not according to the schema."""


LlmExtractor = Callable[[PdfText, str], Extraction]


@dataclass(frozen=True)
class PipelineDeps:
    session_factory: sessionmaker[Session]
    files_dir: Path
    llm: LlmExtractor | None


@dataclass(frozen=True)
class _Evaluated:
    extraction: Extraction  # with the validator's and the classifier's issues added
    classification: Classification | None

    @property
    def fatal(self) -> list[Issue]:
        return [i for i in self.extraction.issues if i.severity == "fatal"]

    @property
    def uncertain(self) -> list[Issue]:
        return [i for i in self.extraction.issues if i.severity == "uncertain"]


def _evaluate(extraction: Extraction, pdf: PdfText) -> _Evaluated:
    issues = [*extraction.issues, *validate(extraction, pdf)]
    result = classify(extraction.to_fields(), pdf.full_text())
    classification = result if isinstance(result, Classification) else None
    if isinstance(result, Issue):
        issues.append(result)
    return _Evaluated(replace(extraction, issues=issues), classification)


def _issues_json(issues: list[Issue]) -> list[dict[str, Any]]:
    return [issue_json(i.code, i.field, i.message) for i in issues]


def _extraction_json(final: Extraction, alternate: Extraction | None) -> dict[str, Any]:
    return {
        "final": extraction_to_json(final),
        "alternate": extraction_to_json(alternate) if alternate is not None else None,
    }


def _finish(
    deps: PipelineDeps,
    doc_id: int,
    status: str,
    issues: list[dict[str, Any]],
    *,
    retryable: bool = False,
    final: Extraction | None = None,
    alternate: Extraction | None = None,
) -> None:
    with deps.session_factory.begin() as s:
        doc = get_document(s, doc_id)
        if doc is None:
            return
        _store(doc, status, issues, retryable, final, alternate)


def _store(
    doc: Document,
    status: str,
    issues: list[dict[str, Any]],
    retryable: bool,
    final: Extraction | None,
    alternate: Extraction | None,
) -> None:
    doc.status, doc.issues, doc.retryable = status, issues, retryable
    doc.processor_version = PROCESSOR_VERSION
    if final is not None:
        doc.extraction = _extraction_json(final, alternate)
        doc.extraction_method = final.method


def invoice_fields(inv: Invoice) -> InvoiceFields:
    return InvoiceFields(
        invoice_number=inv.invoice_number,
        issuer_name=inv.issuer_name,
        issuer_tax_id=inv.issuer_tax_id,
        buyer_name=inv.buyer_name,
        buyer_tax_id=inv.buyer_tax_id,
        issue_date=inv.issue_date,
        fulfillment_date=inv.fulfillment_date,
        due_date=inv.due_date,
        currency=inv.currency,
        gross_amount=inv.gross_amount,
    )


def _new_invoice(f: InvoiceFields, c: Classification, partner_id: int) -> NewInvoice:
    if f.invoice_number is None or f.currency is None or not isinstance(f.gross_amount, Decimal):
        raise ValueError("accepted extraction without invoice number, currency or gross")
    outgoing = c.direction == "outgoing"
    return NewInvoice(
        invoice_number=f.invoice_number,
        issuer_name=f.issuer_name,
        issuer_tax_id=f.issuer_tax_id,
        buyer_name=f.buyer_name,
        buyer_tax_id=f.buyer_tax_id,
        issue_date=f.issue_date,
        fulfillment_date=f.fulfillment_date,
        due_date=f.due_date,
        currency=f.currency,
        gross_amount=f.gross_amount,
        direction=c.direction,
        partner_id=partner_id,
        partner_name=c.partner_name,
        issuer_tax_key=OWN_TAX_KEY if outgoing else None,
        buyer_tax_key=None if outgoing else OWN_TAX_KEY,
    )


def _accept(
    deps: PipelineDeps, doc_id: int, final: _Evaluated, alternate: Extraction | None
) -> None:
    if final.classification is None:
        raise ValueError("accepted extraction without a classification")
    fields = final.extraction.to_fields()
    with deps.session_factory.begin() as s:
        doc = get_document(s, doc_id)
        if doc is None:
            return
        partner = get_or_create_partner(s, final.classification.partner_key)
        try:
            invoice = insert_invoice(s, _new_invoice(fields, final.classification, partner.id))
        except DuplicateInvoiceError as dup:
            issues = [
                issue_json("duplicate_mismatch", cast(FieldName, m), _mismatch_message(m))
                for m in diff(invoice_fields(dup.existing), fields)
            ]
            _store(doc, "duplicate", issues, False, final.extraction, alternate)
            doc.invoice_id = dup.existing.id
            return
        _store(doc, "waiting_fx", [], False, final.extraction, alternate)
        doc.invoice_id = invoice.id


_FIELD_LABELS = {
    "buyer_tax_id": "vevő adószáma",
    "currency": "pénznem",
    "due_date": "fizetési határidő",
    "fulfillment_date": "teljesítés dátuma",
    "gross_amount": "bruttó végösszeg",
    "issue_date": "kiállítás dátuma",
}


def _mismatch_message(field: str) -> str:
    return f"Ugyanez a számla korábban más adattal érkezett: {_FIELD_LABELS.get(field, field)}."


def _choose(rules: _Evaluated, llm: _Evaluated) -> tuple[_Evaluated, _Evaluated]:
    """(final, alternate): the one with fewer uncertain issues; rules on a tie."""
    def rank(e: _Evaluated) -> tuple[int, int]:
        return (len(e.fatal), len(e.uncertain))

    return (llm, rules) if rank(llm) < rank(rules) else (rules, llm)


def process_document(doc_id: int, deps: PipelineDeps) -> None:
    try:
        _process(doc_id, deps)
    except Exception:
        log.exception("document %s: unexpected error", doc_id)
        _finish(deps, doc_id, "error", [issue_json("internal")], retryable=True)


def _process(doc_id: int, deps: PipelineDeps) -> None:
    with deps.session_factory() as s:
        doc = get_document(s, doc_id)
        if doc is None:
            return
        sha = doc.sha256
    try:
        pdf = read_pdf(pdf_path(deps.files_dir, sha))
    except PdfReadError as exc:
        log.info("document %s: unreadable PDF (%s)", doc_id, exc.code)
        _finish(deps, doc_id, "error", [issue_json(exc.code)])
        return

    rules = _evaluate(extract_rules(pdf), pdf)
    if rules.fatal:
        _finish(deps, doc_id, "error", _issues_json(rules.fatal), final=rules.extraction)
        return

    final, alternate = rules, None
    if rules.uncertain and deps.llm is not None:
        try:
            llm = _evaluate(deps.llm(pdf, sha), pdf)
        except (LlmUnavailable, LlmInvalidResponse) as exc:
            if isinstance(exc, LlmLimitReached):
                code = "llm_limit_reached"
            elif isinstance(exc, LlmUnavailable):
                code = "llm_unavailable"
            else:
                code = "llm_invalid_response"
            log.warning("document %s: %s (%s)", doc_id, code, exc)
            _finish(
                deps, doc_id, "error", [issue_json(code)], retryable=True, final=rules.extraction
            )
            return
        final, alternate = _choose(rules, llm)

    other = alternate.extraction if alternate is not None else None
    if final.fatal:
        _finish(deps, doc_id, "error", _issues_json(final.fatal), final=final.extraction,
                alternate=other)  # fmt: skip
        return
    if final.uncertain:
        _finish(deps, doc_id, "review", _issues_json(final.uncertain), final=final.extraction,
                alternate=other)  # fmt: skip
        return
    _accept(deps, doc_id, final, other)
