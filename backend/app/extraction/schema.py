"""The common result of both extractors (ARCHITECTURE.md 1.)."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any, Literal, cast, get_args

FieldName = Literal[
    "invoice_number",
    "issuer_name",
    "issuer_tax_id",
    "buyer_name",
    "buyer_tax_id",
    "issue_date",
    "fulfillment_date",
    "due_date",
    "currency",
    "gross_amount",
]
FIELD_NAMES: tuple[FieldName, ...] = get_args(FieldName)
TotalName = Literal["net", "vat"]
Severity = Literal["fatal", "uncertain", "info"]
Method = Literal["rules", "llm"]
Kind = Literal["invoice", "credit_note", "proforma"]

PROCESSOR_VERSION = "1"

ISSUE_CODES: dict[str, tuple[Severity, str]] = {
    # fatal
    "not_pdf": ("fatal", "A fájl nem PDF."),
    "too_large": ("fatal", "A fájl túl nagy."),
    "corrupt_pdf": ("fatal", "A PDF sérült, nem olvasható."),
    "encrypted": ("fatal", "A PDF jelszóval védett."),
    "no_text": ("fatal", "Nincs kiolvasható szöveg."),
    "not_invoice": ("fatal", "Nem számla (díjbekérő, proforma vagy előlegbekérő)."),
    "own_company_missing": (
        "fatal",
        "A Nordwind Solutions Kft. egyik oldalon sem szerepel, az irány nem dönthető el.",
    ),
    "unsupported_currency": ("fatal", "A pénznemhez nincs MNB-árfolyam."),
    # uncertain
    "missing_field": ("uncertain", "Hiányzó mező."),
    "ambiguous_field": ("uncertain", "A mezőnek több, egymásnak ellentmondó értéke van."),
    "date_format_ambiguous": ("uncertain", "A dátum formátuma nem egyértelmű (nap/hónap)."),
    "gross_mismatch": ("uncertain", "A bruttó végösszeg nem egyezik a nettó és az ÁFA összegével."),
    "due_date_before_issue": ("uncertain", "A fizetési határidő korábbi a kiállítás napjánál."),
    "party_roles_unclear": ("uncertain", "Nem dönthető el, ki a kiállító és ki a vevő."),
    "own_company_role_unclear": (
        "uncertain",
        "A Nordwind Solutions Kft. szerepel, de a szerepköre nem dönthető el.",
    ),
    "partner_tax_id_missing": ("uncertain", "Hiányzik a partner adószáma."),
    "value_not_in_source": ("uncertain", "Az érték nem található a számla szövegében."),
    # info
    "huf_line_ignored": (
        "info",
        "A forintos átszámítást figyelmen kívül hagytuk, az MNB-árfolyammal számolunk.",
    ),
    "due_date_computed": ("info", "A fizetési határidőt a fizetési feltételből számoltuk."),
    "date_order_from_terms": ("info", "A nap/hónap sorrendet a fizetési feltétel döntötte el."),
    "credit_note": ("info", "Jóváíró vagy sztornó számla, negatív összeggel számít."),
    # processing
    "interrupted": ("fatal", "A feldolgozás megszakadt, újrapróbálható."),
    "internal": ("fatal", "Belső hiba a feldolgozás közben."),
    "llm_unavailable": ("info", "Az LLM-tartalék nem érhető el."),
    "llm_limit_reached": (
        "info",
        "Az LLM napi híváskorlátja elfogyott, másnap újrapróbálható.",
    ),
    "llm_invalid_response": ("info", "Az LLM érvénytelen választ adott."),
    "fx_unavailable": ("info", "Az MNB-árfolyam most nem érhető el, később újrapróbáljuk."),
    "fx_future_date": ("info", "A teljesítés napjára még nincs MNB-árfolyam."),
    "duplicate_mismatch": ("info", "Ugyanez a számla korábban eltérő adatokkal érkezett."),
}

FieldValue = str | date | Decimal


@dataclass(frozen=True)
class Field:
    value: FieldValue
    raw: str
    page: int
    line_id: str
    label: str | None
    bbox: tuple[float, float, float, float] | None = None


@dataclass(frozen=True)
class Issue:
    code: str
    severity: Severity
    message: str
    field: FieldName | None = None


@dataclass(frozen=True)
class InvoiceFields:
    invoice_number: str | None
    issuer_name: str | None
    issuer_tax_id: str | None
    buyer_name: str | None
    buyer_tax_id: str | None
    issue_date: date | None
    fulfillment_date: date | None
    due_date: date | None
    currency: str | None
    gross_amount: Decimal | None


_FIELD_TYPES: dict[FieldName, type] = {
    "invoice_number": str,
    "issuer_name": str,
    "issuer_tax_id": str,
    "buyer_name": str,
    "buyer_tax_id": str,
    "issue_date": date,
    "fulfillment_date": date,
    "due_date": date,
    "currency": str,
    "gross_amount": Decimal,
}


@dataclass
class Extraction:
    method: Method
    fields: dict[FieldName, Field]
    totals: dict[TotalName, Field]
    issues: list[Issue]
    kind: Kind = "invoice"

    def to_fields(self) -> InvoiceFields:
        values: dict[str, Any] = {}
        for name in FIELD_NAMES:
            f = self.fields.get(name)
            values[name] = f.value if f and isinstance(f.value, _FIELD_TYPES[name]) else None
        return InvoiceFields(**values)


def _value_to_json(value: FieldValue) -> dict[str, str]:
    if isinstance(value, Decimal):
        return {"type": "decimal", "value": str(value)}
    if isinstance(value, date):
        return {"type": "date", "value": value.isoformat()}
    return {"type": "str", "value": value}


def _value_from_json(d: dict[str, str]) -> FieldValue:
    kind, value = d["type"], d["value"]
    if kind == "decimal":
        return Decimal(value)
    if kind == "date":
        return date.fromisoformat(value)
    return value


def _field_to_json(f: Field) -> dict[str, Any]:
    return {
        "value": _value_to_json(f.value),
        "raw": f.raw,
        "page": f.page,
        "line_id": f.line_id,
        "label": f.label,
        "bbox": list(f.bbox) if f.bbox is not None else None,
    }


def _field_from_json(d: dict[str, Any]) -> Field:
    bbox = d.get("bbox")
    return Field(
        value=_value_from_json(d["value"]),
        raw=d["raw"],
        page=d["page"],
        line_id=d["line_id"],
        label=d.get("label"),
        bbox=cast(tuple[float, float, float, float], tuple(bbox)) if bbox is not None else None,
    )


def extraction_to_json(e: Extraction) -> dict[str, Any]:
    return {
        "method": e.method,
        "kind": e.kind,
        "fields": {name: _field_to_json(f) for name, f in e.fields.items()},
        "totals": {name: _field_to_json(f) for name, f in e.totals.items()},
        "issues": [
            {"code": i.code, "severity": i.severity, "message": i.message, "field": i.field}
            for i in e.issues
        ],
    }


def extraction_from_json(d: dict[str, Any]) -> Extraction:
    return Extraction(
        method=d["method"],
        fields={name: _field_from_json(f) for name, f in d["fields"].items()},
        totals={name: _field_from_json(f) for name, f in d["totals"].items()},
        issues=[
            Issue(code=i["code"], severity=i["severity"], message=i["message"], field=i["field"])
            for i in d["issues"]
        ],
        kind=d.get("kind", "invoice"),
    )



def issue(code: str, field: FieldName | None = None, message: str | None = None) -> Issue:
    """An Issue with the severity and default message registered in ISSUE_CODES."""
    severity, default = ISSUE_CODES[code]
    return Issue(code=code, severity=severity, message=message or default, field=field)
