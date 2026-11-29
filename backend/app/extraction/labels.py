"""Multilingual label dictionary and label detection in PDF lines."""

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from app.extraction.normalize.tax_ids import find_tax_ids
from app.pdf.text import PdfText, Segment

LabelKey = Literal[
    "invoice_number",
    "issue_date",
    "fulfillment_date",
    "due_date",
    "payable",
    "gross_total",
    "net_total",
    "vat_total",
    "carried_forward",
    "seller",
    "buyer",
    "tax_id",
    "payment_terms",
    "credit_note",
    "proforma",
    "fx_conversion",
]

LABELS: dict[LabelKey, tuple[str, ...]] = {
    "invoice_number": (
        "Számlaszám", "Számla sorszáma", "Invoice No.", "Invoice number", "Invoice #",
        "Rechnungsnummer", "Rechnung Nr.", "N° de facture", "Facture n°", "Número de factura",
        "Factura nº", "Factura n.º", "Nº de factura", "Numero fattura", "Fattura n.",
        "Numer faktury", "Faktura nr", "Faktura VAT nr", "Sorszám", "Díjbekérő száma",
    ),
    "issue_date": (
        "Kiállítás dátuma", "Számla kelte", "Kelt", "Invoice date", "Date of issue", "Issue date",
        "Rechnungsdatum", "Ausstellungsdatum", "Date de facture", "Date d'émission",
        "Fecha de factura", "Fecha de emisión", "Data fattura", "Data di emissione",
        "Data wystawienia",
    ),
    "fulfillment_date": (
        "Teljesítés dátuma", "Teljesítés kelte", "Teljesítés", "Delivery date", "Date of supply",
        "Service date", "Tax point", "Leistungsdatum", "Lieferdatum", "Date de livraison",
        "Date de prestation", "Fecha de operación", "Fecha de entrega", "Data di consegna",
        "Data consegna", "Data operazione", "Data prestazione", "Supply date", "Data sprzedaży",
        "Data dostawy", "Data wykonania usługi",
    ),
    "due_date": (
        "Fizetési határidő", "Esedékesség", "Due date", "Payment due", "Fälligkeitsdatum",
        "Fällig am", "Zahlbar bis", "Date d'échéance", "Échéance", "Fecha de vencimiento",
        "Vencimiento", "Data di scadenza", "Data scadenza", "Scadenza", "Termin płatności",
    ),
    "payable": (
        "Fizetendő", "Fizetendő összeg", "Amount due", "Total due", "Balance due", "Zahlbetrag",
        "Zu zahlen", "Net à payer", "Montant à payer", "Total a pagar", "Importe a pagar",
        "Totale da pagare", "Do zapłaty",
    ),
    "gross_total": (
        "Bruttó összesen", "Végösszeg", "Összesen", "Grand total", "Total", "Gesamtbetrag",
        "Rechnungsbetrag", "Total TTC", "Total factura", "Totale documento", "Razem brutto",
    ),
    "net_total": (
        "Nettó összesen", "Nettó", "Subtotal", "Net amount", "Zwischensumme", "Nettobetrag",
        "Total HT", "Base imponible", "Imponibile", "Razem netto",
    ),
    "vat_total": (
        "ÁFA", "ÁFA összesen", "VAT", "Tax", "MwSt.", "USt.", "TVA", "IVA", "Podatek VAT",
    ),
    "carried_forward": (
        "Áthozat", "Részösszeg", "Carried forward", "Subtotal this page", "Übertrag", "Report",
        "Suma", "Riporto", "Przeniesienie",
    ),
    "seller": (
        "Eladó", "Szállító", "Kiállító", "Seller", "Supplier", "From", "Verkäufer", "Lieferant",
        "Rechnungssteller", "Émetteur", "Fournisseur", "Vendeur", "Emisor", "Proveedor",
        "Fornitore", "Cedente", "Sprzedawca",
    ),
    "buyer": (
        "Vevő", "Megrendelő", "Buyer", "Bill to", "Customer", "Sold to", "Käufer", "Kunde",
        "Rechnungsempfänger", "Client", "Acheteur", "Destinataire", "Cliente", "Comprador",
        "Committente", "Cessionario", "Nabywca", "Invoice to", "Spett.le",
        "Facturé à",
    ),
    "tax_id": (
        "Adószám", "Közösségi adószám", "Tax ID", "VAT No.", "VAT number", "EIN", "USt-IdNr.",
        "Steuernummer", "N° TVA", "NIF", "CIF", "P.IVA", "Partita IVA", "NIP",
    ),
    "payment_terms": (
        "Fizetési feltétel", "Payment terms", "Zahlungsbedingungen", "Conditions de paiement",
        "Condiciones de pago", "Termini di pagamento", "Pagamento", "Warunki płatności",
    ),
    "credit_note": (
        "Jóváíró számla", "Helyesbítő számla", "Sztornó", "Credit note", "Gutschrift", "Avoir",
        "Nota de crédito", "Nota di credito", "Faktura korygująca",
    ),
    "proforma": (
        "Díjbekérő", "Proforma", "Előlegbekérő", "Pro forma invoice", "Proformarechnung",
        "Facture pro forma", "Factura proforma", "Fattura proforma", "Faktura pro forma",
    ),
    "fx_conversion": (
        "Árfolyam", "ÁFA forintban", "HUF-ban", "Exchange rate", "Wechselkurs", "Kurs",
        "Taux de change", "Tipo de cambio", "Tasso di cambio",
    ),
}  # fmt: skip

# A label may start a segment or follow one of these separators ("Kelt / Issue date").
_LABEL_START_AFTER = "/|·("
# A VAT/tax label followed by a tax id names the id, not an amount ("VAT: GB123456789").
_TAX_ID_LABEL_KEYS: frozenset[LabelKey] = frozenset({"vat_total"})


def _fold_char(c: str) -> str:
    if c in "°º":
        return "o"
    decomposed = unicodedata.normalize("NFKD", c.lower().replace("ł", "l"))
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def normalize_label_text(s: str) -> str:
    """Lowercase, strip accents, trailing ':', '#', '.', and collapse whitespace."""
    folded = "".join(_fold_char(c) for c in s)
    return " ".join(folded.split()).rstrip(":#. ").strip()


_TOKEN_RE = re.compile(r"[^\W_]+|#")
# Punctuation that belongs to the label itself: "No.", "Datum:", "Facture n° :".
_LABEL_TAIL_RE = re.compile(r"\.*(?:\s*[:#])*")


@dataclass(frozen=True)
class _Token:
    text: str
    start: int  # index in the original string
    end: int


def _tokens(s: str) -> list[_Token]:
    folded: list[str] = []
    origin: list[int] = []
    for i, c in enumerate(s):
        for f in _fold_char(c):
            folded.append(f)
            origin.append(i)
    text = "".join(folded)
    return [
        _Token(m.group(0), origin[m.start()], origin[m.end() - 1] + 1)
        for m in _TOKEN_RE.finditer(text)
    ]


_LABEL_TOKENS: list[tuple[LabelKey, str, tuple[str, ...]]] = sorted(
    (
        (key, label, tuple(t.text for t in _tokens(label)))
        for key, labels in LABELS.items()
        for label in labels
    ),
    key=lambda item: -len(item[2]),
)


@dataclass(frozen=True)
class LabelHit:
    key: LabelKey
    line_id: str
    page: int
    segment_index: int
    end: int
    x0: float
    x1: float
    text: str

    @property
    def start(self) -> int:
        return self.end - len(self.text)


def _may_start_label(text: str, start: int) -> bool:
    before = text[:start].rstrip()
    return not before or before[-1] in _LABEL_START_AFTER


def _segment_hits(segment: Segment) -> list[tuple[int, int, LabelKey]]:
    """(start, end, key) of the labels in one segment, longest first on overlaps."""
    tokens = _tokens(segment.text)
    words = [t.text for t in tokens]
    found: list[tuple[int, int, LabelKey]] = []
    for key, _label, label_tokens in _LABEL_TOKENS:
        n = len(label_tokens)
        for i in range(len(words) - n + 1):
            if tuple(words[i : i + n]) == label_tokens:
                start, end = tokens[i].start, tokens[i + n - 1].end
                tail = _LABEL_TAIL_RE.match(segment.text, end)
                end = tail.end() if tail else end
                if _may_start_label(segment.text, start):
                    found.append((start, end, key))
    found.sort(key=lambda f: (-(f[1] - f[0]), f[0]))
    chosen: list[tuple[int, int, LabelKey]] = []
    for start, end, key in found:
        if all(end <= s or start >= e for s, e, _ in chosen):
            chosen.append((start, end, key))
    chosen.sort()
    return chosen


def find_all_labels(pdf: PdfText) -> list[LabelHit]:
    """Every label occurrence in reading order."""
    hits: list[LabelHit] = []
    for line in pdf.lines():
        for index, segment in enumerate(line.segments):
            length = max(len(segment.text), 1)
            width = segment.x1 - segment.x0
            for start, end, key in _segment_hits(segment):
                if key in _TAX_ID_LABEL_KEYS and find_tax_ids(segment.text[end:]):
                    key = "tax_id"
                hits.append(
                    LabelHit(
                        key=key,
                        line_id=line.id,
                        page=line.page,
                        segment_index=index,
                        end=end,
                        x0=segment.x0 + width * start / length,
                        x1=segment.x0 + width * end / length,
                        text=segment.text[start:end],
                    )
                )
    return hits


def hits_for(hits: Sequence[LabelHit], key: LabelKey) -> list[LabelHit]:
    return [h for h in hits if h.key == key]
