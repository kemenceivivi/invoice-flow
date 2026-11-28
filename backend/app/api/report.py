"""GET /report: computed on every request from the completed invoices."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import get_session_factory
from app.api.schemas import ExcludedOut, MonthOut, PartnerOut, ReportOut
from app.db.repositories import excluded_counts, report_rows
from app.report.aggregate import monthly_series, partner_totals

router = APIRouter()


@router.get("/report")
def read_report(sf: Annotated[sessionmaker[Session], Depends(get_session_factory)]) -> ReportOut:
    with sf() as s:
        rows = report_rows(s)
        excluded = excluded_counts(s)
    return ReportOut(
        months=[MonthOut(month=m.month, incoming=m.incoming, outgoing=m.outgoing)
                for m in monthly_series(rows)],
        partners=[
            PartnerOut(id=p.id, name=p.name, name_variants=p.name_variants,
                       incoming=p.incoming, outgoing=p.outgoing)
            for p in partner_totals(rows)
        ],
        excluded=ExcludedOut(**excluded),
    )  # fmt: skip
