"""Generated test invoices and their hand-written expected values.

Every company except ours is invented. Coordinates are in points from the top-left corner of an
A4 page; ``y`` is the text baseline. The expected values are written by hand from the layout
below, never from extractor output.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal
from typing import Literal

from app.extraction.schema import InvoiceFields

Item = tuple[float, float, str, float]  # (x, y, text, font size)

OWN_NAME = "Nordwind Solutions Kft."
OWN_ADDRESS = "Infopark sétány 7., 1117 Budapest"
OWN_TAX_ID = "26481937-2-43"
OWN_EU_VAT = "HU26481937"

LEFT, RIGHT = 50.0, 320.0
STEP = 15.0


@dataclass(frozen=True)
class Expected(InvoiceFields):
    direction: Literal["incoming", "outgoing"] | None = None
    issue_codes: frozenset[str] = frozenset()


@dataclass(frozen=True)
class FixtureSpec:
    name: str
    pages: list[list[Item]]
    expected: Expected | None


def t(x: float, y: float, text: str, size: float = 10.0) -> Item:
    return (x, y, text, size)


def column(x: float, y: float, lines: list[str]) -> list[Item]:
    """Lines stacked downwards from y."""
    return [t(x, y + i * STEP, text) for i, text in enumerate(lines)]


def pairs(x_label: float, x_value: float, y: float, rows: list[tuple[str, str]]) -> list[Item]:
    """Label on the left, value on the right, one row per pair."""
    items: list[Item] = []
    for i, (label, value) in enumerate(rows):
        items += [t(x_label, y + i * STEP, label), t(x_value, y + i * STEP, value)]
    return items


def item_table(y: float, header: list[str], rows: list[list[str]]) -> list[Item]:
    xs = [LEFT, 300.0, 380.0, 460.0]
    items: list[Item] = []
    for r, cells in enumerate([header, *rows]):
        items += [t(xs[c], y + r * STEP, cell) for c, cell in enumerate(cells)]
    return items


def d(year: int, month: int, day: int) -> date:
    return date(year, month, day)


# --- Hungarian layouts ------------------------------------------------------------------------


def hu_invoice(
    *,
    title: str = "SZÁMLA",
    issuer: tuple[str, str, str],
    buyer: tuple[str, str, str],
    details: list[tuple[str, str]],
    items: list[list[str]],
    totals: list[tuple[str, str]],
    notes: Sequence[str] = (),
) -> list[Item]:
    """A one-page Hungarian invoice: parties side by side, label/value table, items, totals."""
    page = [t(LEFT, 50, title, 18)]
    page += column(LEFT, 90, ["Eladó:", issuer[0], issuer[1], f"Adószám: {issuer[2]}"])
    page += column(RIGHT, 90, ["Vevő:", buyer[0], buyer[1], f"Adószám: {buyer[2]}"])
    page += pairs(LEFT, 200, 180, details)
    table_y = 190 + STEP * len(details) + 20
    page += item_table(table_y, ["Megnevezés", "Nettó", "ÁFA", "Bruttó"], items)
    totals_y = table_y + STEP * (len(items) + 1) + 30
    page += pairs(LEFT, RIGHT, totals_y, totals)
    page += column(LEFT, totals_y + STEP * len(totals) + 30, list(notes))
    return page


OWN = (OWN_NAME, OWN_ADDRESS, OWN_TAX_ID)
ALFA = ("Alfa Szerviz Kft.", "1095 Budapest, Soroksári út 12.", "12345678-2-41")


def hu_table_page(net: str, vat: str, gross: str) -> list[Item]:
    return hu_invoice(
        issuer=ALFA,
        buyer=OWN,
        details=[
            ("Számlaszám:", "ASZ-2026/0142"),
            ("Számla kelte:", "2026.03.01."),
            ("Teljesítés dátuma:", "2026.03.01."),
            ("Fizetési határidő:", "2026.03.15."),
            ("Fizetési mód:", "Átutalás"),
        ],
        items=[["Rendszerkarbantartás, 2026. február", net, vat, gross]],
        totals=[("Nettó összesen:", net), ("ÁFA összesen (27%):", vat), ("Fizetendő:", gross)],
    )


HU_TABLE = [hu_table_page("972 100 Ft", "262 467 Ft", "1 234 567 Ft")]

HU_TABLE_EXPECTED = Expected(
    invoice_number="ASZ-2026/0142",
    issuer_name="Alfa Szerviz Kft.",
    issuer_tax_id="12345678-2-41",
    buyer_name=OWN_NAME,
    buyer_tax_id=OWN_TAX_ID,
    issue_date=d(2026, 3, 1),
    fulfillment_date=d(2026, 3, 1),
    due_date=d(2026, 3, 15),
    currency="HUF",
    gross_amount=Decimal("1234567"),
    direction="incoming",
)


def hu_simple(
    *,
    title: str = "SZÁMLA",
    number_label: str = "Számlaszám:",
    issuer: tuple[str, str, str],
    buyer: tuple[str, str, str] = OWN,
    number: str,
    dates: list[tuple[str, str]],
    net: str,
    vat: str,
    gross: str,
    item: str = "Szolgáltatás",
    payable_label: str = "Fizetendő:",
    extra_totals: Sequence[tuple[str, str]] = (),
    notes: Sequence[str] = (),
) -> list[list[Item]]:
    return [
        hu_invoice(
            title=title,
            issuer=issuer,
            buyer=buyer,
            details=[(number_label, number), *dates],
            items=[[item, net, vat, gross]],
            totals=[
                ("Nettó összesen:", net),
                ("ÁFA összesen (27%):", vat),
                (payable_label, gross),
                *extra_totals,
            ],
            notes=notes,
        )
    ]


# --- Foreign layouts --------------------------------------------------------------------------

EN_LETTERHEAD_BILLTO = [
    [
        t(LEFT, 50, "Brightline Software Inc.", 16),
        *column(LEFT, 70, ["1200 Pine Avenue, Portland, OR 97205, USA", "EIN 98-7654321"]),
        t(400, 50, "INVOICE", 18),
        *column(LEFT, 140, ["Bill to", OWN_NAME, OWN_ADDRESS, "Hungary", f"VAT: {OWN_EU_VAT}"]),
        *pairs(
            RIGHT,
            430,
            140,
            [
                ("Invoice #:", "INV-10482"),
                ("Invoice date:", "March 2, 2026"),
                ("Service date:", "03/02/2026"),
                ("Due date:", "04/16/2026"),
            ],
        ),
        *item_table(250, ["Description", "Qty", "Unit price", "Amount"], [
            ["Cloud hosting, March 2026", "1", "$2,500.00", "$2,500.00"],
        ]),
        *pairs(RIGHT, 460, 320, [
            ("Subtotal", "$2,500.00"),
            ("Tax (0%)", "$0.00"),
            ("Total due", "$2,500.00"),
        ]),
        t(LEFT, 400, "Payment terms: wire transfer within 45 days."),
    ]
]

DE_ERP = [
    [
        t(LEFT, 50, "Kessler Industrietechnik GmbH", 16),
        *column(LEFT, 70, ["Hafenstraße 21, 20457 Hamburg, Deutschland", "USt-IdNr.: DE234567891"]),
        *column(LEFT, 130, ["Rechnungsempfänger:", OWN_NAME, OWN_ADDRESS, "Ungarn",
                            f"USt-IdNr.: {OWN_EU_VAT}"]),
        t(LEFT, 230, "RECHNUNG", 16),
        t(LEFT, 260, "Rechnungsnummer"), t(170, 260, "Rechnungsdatum"),
        t(290, 260, "Leistungsdatum"), t(410, 260, "Fällig am"),
        t(LEFT, 275, "RE-2026-0315"), t(170, 275, "05.03.2026"),
        t(290, 275, "28.02.2026"), t(410, 275, "04.04.2026"),
        *item_table(320, ["Bezeichnung", "Menge", "Einzelpreis", "Gesamt"], [
            ["Wartung Hydraulikanlage", "1", "1.234,56 €", "1.234,56 €"],
        ]),
        *pairs(RIGHT, 460, 380, [
            ("Nettobetrag", "1.234,56 €"),
            ("USt. 0 %", "0,00 €"),
            ("Gesamtbetrag", "1.234,56 €"),
        ]),
        t(LEFT, 450, "Steuerschuldnerschaft des Leistungsempfängers."),
    ]
]

FR_FACTURE = [
    [
        t(LEFT, 50, "Clairval Études SARL", 16),
        *column(LEFT, 70, ["7 quai des Tanneurs, 67000 Strasbourg, France",
                           "N° TVA : FR 45 123 456 789"]),
        t(400, 50, "FACTURE", 18),
        *column(RIGHT, 120, ["Client :", OWN_NAME, OWN_ADDRESS, "Hongrie",
                             f"N° TVA : {OWN_EU_VAT}"]),
        *pairs(LEFT, 180, 220, [
            ("Facture n° :", "FC-2026-077"),
            ("Date de facture :", "15 mars 2026"),
            ("Date de prestation :", "13 mars 2026"),
            ("Date d'échéance :", "14 avril 2026"),
        ]),
        *item_table(310, ["Désignation", "Quantité", "Prix unitaire", "Montant HT"], [
            ["Mission de conseil", "1", "1 234,56 €", "1 234,56 €"],
        ]),
        *pairs(RIGHT, 460, 370, [
            ("Total HT", "1 234,56 €"),
            ("TVA 0 %", "0,00 €"),
            ("Net à payer", "1 234,56 €"),
        ]),
        t(LEFT, 440, "Autoliquidation de la TVA par le preneur."),
    ]
]

ES_FACTURA = [
    [
        t(LEFT, 50, "FACTURA", 18),
        *column(LEFT, 90, ["Emisor:", "Talleres Montejo S.L.", "Calle Mayor 10, 28013 Madrid",
                           "NIF/CIF: ESB87654321"]),
        *column(RIGHT, 90, ["Cliente:", OWN_NAME, OWN_ADDRESS, f"NIF-IVA: {OWN_EU_VAT}"]),
        *pairs(LEFT, 200, 180, [
            ("Factura n.º:", "F-2026-0211"),
            ("Fecha de factura:", "10/03/2026"),
            ("Fecha de operación:", "03/03/2026"),
            ("Vencimiento:", "25/03/2026"),
        ]),
        *item_table(260, ["Concepto", "Cantidad", "Precio", "Importe"], [
            ["Desarrollo de software", "1", "2.000,00 €", "2.000,00 €"],
        ]),
        *pairs(RIGHT, 460, 320, [
            ("Base imponible", "2.000,00 €"),
            ("IVA 0 %", "0,00 €"),
            ("Total a pagar", "2.000,00 €"),
        ]),
        t(LEFT, 390, "Inversión del sujeto pasivo."),
    ]
]

IT_FATTURA = [
    [
        t(LEFT, 50, "Ventura Logistica S.r.l.", 16),
        *column(LEFT, 70, ["Via Roma 45, 20121 Milano, Italia", "P.IVA IT09876543210"]),
        t(400, 50, "FATTURA", 18),
        *column(RIGHT, 120, ["Spett.le", OWN_NAME, OWN_ADDRESS, "Ungheria",
                             f"P.IVA {OWN_EU_VAT}"]),
        *pairs(LEFT, 180, 220, [
            ("Fattura n.", "2026/118"),
            ("Data fattura:", "16/03/2026"),
            ("Data consegna:", "13/03/2026"),
            ("Scadenza:", "15/04/2026"),
        ]),
        *item_table(300, ["Descrizione", "Quantità", "Prezzo", "Importo"], [
            ["Trasporto merci Milano-Budapest", "1", "845,00 €", "845,00 €"],
        ]),
        *pairs(RIGHT, 460, 360, [
            ("Imponibile", "845,00 €"),
            ("IVA 0 %", "0,00 €"),
            ("Totale da pagare", "845,00 €"),
        ]),
        t(LEFT, 430, "Operazione non imponibile, inversione contabile."),
    ]
]

PL_FAKTURA = [
    [
        t(LEFT, 50, "Faktura VAT nr FV/2026/03/045", 16),
        *column(LEFT, 90, ["Sprzedawca:", "Odra Informatyka Sp. z o.o.",
                           "ul. Długa 17, 80-827 Gdańsk", "NIP: PL5213456789"]),
        *column(RIGHT, 90, ["Nabywca:", OWN_NAME, OWN_ADDRESS, f"NIP: {OWN_EU_VAT}"]),
        *pairs(LEFT, 200, 180, [
            ("Data wystawienia:", "15.03.2026"),
            ("Data sprzedaży:", "15.03.2026"),
            ("Termin płatności:", "29.03.2026"),
        ]),
        *item_table(250, ["Nazwa", "Ilość", "Cena netto", "Wartość netto"], [
            ["Wdrożenie systemu", "1", "4 000,00 zł", "4 000,00 zł"],
        ]),
        *pairs(RIGHT, 460, 310, [
            ("Wartość netto", "4 000,00 zł"),
            ("VAT 0 %", "0,00 zł"),
            ("Do zapłaty", "4 000,00 zł"),
        ]),
        t(LEFT, 380, "Odwrotne obciążenie."),
    ]
]

GB_BUYER_FIRST = [
    [
        t(400, 50, "INVOICE", 18),
        *column(LEFT, 90, ["Invoice to:", "Harbour Analytics Ltd.",
                           "14 King Street, Manchester M2 4LQ", "United Kingdom",
                           "VAT: GB987654321"]),
        *pairs(RIGHT, 430, 90, [
            ("Invoice No.:", "NW-2026-0031"),
            ("Invoice date:", "20/03/2026"),
            ("Supply date:", "20/03/2026"),
            ("Due date:", "19/04/2026"),
        ]),
        *column(LEFT, 200, ["Supplier:", OWN_NAME, OWN_ADDRESS, "Hungary",
                            f"VAT: {OWN_EU_VAT}"]),
        *item_table(300, ["Description", "Qty", "Unit price", "Amount"], [
            ["Data platform consulting, March 2026", "1", "£3,200.00", "£3,200.00"],
        ]),
        *pairs(RIGHT, 460, 360, [
            ("Subtotal", "£3,200.00"),
            ("VAT 0%", "£0.00"),
            ("Total due", "£3,200.00"),
        ]),
        t(LEFT, 430, "Reverse charge: customer to account for VAT."),
    ]
]

BILINGUAL_HU_EN = [
    [
        t(LEFT, 50, "SZÁMLA / INVOICE", 18),
        *column(LEFT, 90, ["Eladó / Seller:", OWN_NAME, OWN_ADDRESS,
                           f"Adószám / VAT No.: {OWN_EU_VAT}"]),
        *column(RIGHT, 90, ["Vevő / Buyer:", "Alpenblick Handels GmbH",
                            "Landstraßer Hauptstraße 9, 1030 Wien",
                            "Adószám / VAT No.: ATU87654321"]),
        *pairs(LEFT, 230, 180, [
            ("Számlaszám / Invoice No.:", "NW-2026-0042"),
            ("Kelt / Issue date:", "2026.03.10."),
            ("Teljesítés / Delivery date:", "2026.03.10."),
            ("Fizetési határidő / Due date:", "2026.03.25."),
        ]),
        *item_table(260, ["Megnevezés / Description", "Nettó / Net", "ÁFA / VAT",
                          "Bruttó / Gross"], [
            ["Szoftverfejlesztés / Software development", "1 500,00 EUR", "0,00 EUR",
             "1 500,00 EUR"],
        ]),
        *pairs(RIGHT, 460, 320, [
            ("Nettó összesen:", "1 500,00 EUR"),
            ("Total net:", "1 500,00 EUR"),
            ("ÁFA összesen:", "0,00 EUR"),
            ("Total VAT:", "0,00 EUR"),
            ("Fizetendő:", "1 500,00 EUR"),
            ("Amount due:", "1 500,00 EUR"),
        ]),
        t(LEFT, 430, "Közösségen belüli szolgáltatás / Intra-Community supply of services."),
    ]
]

DELTA = ("Delta Építő Zrt.", "1139 Budapest, Váci út 99.", "23456789-2-41")

MULTIPAGE_TOTAL_PAGE2 = [
    [
        t(LEFT, 50, "SZÁMLA", 18),
        *column(LEFT, 90, ["Eladó:", DELTA[0], DELTA[1], f"Adószám: {DELTA[2]}"]),
        *column(RIGHT, 90, ["Vevő:", OWN_NAME, OWN_ADDRESS, f"Adószám: {OWN_TAX_ID}"]),
        *pairs(LEFT, 200, 180, [
            ("Számlaszám:", "DE-2026-00087"),
            ("Számla kelte:", "2026.03.05."),
            ("Teljesítés dátuma:", "2026.03.04."),
            ("Fizetési határidő:", "2026.04.04."),
        ]),
        *item_table(260, ["Megnevezés", "Mennyiség", "Egységár", "Nettó"], [
            [f"Irodafelújítás, {n}. ütem", "1", "100 000 Ft", "100 000 Ft"] for n in range(1, 9)
        ]),
        *pairs(RIGHT, 460, 420, [("Részösszeg:", "800 000 Ft"), ("Áthozat:", "800 000 Ft")]),
        t(LEFT, 800, "1. oldal / 2"),
    ],
    [
        *pairs(RIGHT, 460, 60, [("Áthozat:", "800 000 Ft")]),
        *item_table(90, ["Megnevezés", "Mennyiség", "Egységár", "Nettó"], [
            ["Irodafelújítás, 9. ütem", "1", "100 000 Ft", "100 000 Ft"],
            ["Irodafelújítás, 10. ütem", "1", "100 000 Ft", "100 000 Ft"],
        ]),
        *pairs(RIGHT, 460, 170, [
            ("Nettó összesen:", "1 000 000 Ft"),
            ("ÁFA (27%):", "270 000 Ft"),
            ("Fizetendő:", "1 270 000 Ft"),
        ]),
        t(LEFT, 800, "2. oldal / 2"),
    ],
]

EPSILON = ("Epsilon Gépészet Kft.", "6720 Szeged, Kárász utca 3.", "34567890-2-06")
ETA = ("Éta Nyomda Bt.", "9024 Győr, Baross Gábor út 18.", "45678901-1-08")
THETA = ("Théta Fordítóiroda Kft.", "4024 Debrecen, Piac utca 40.", "56789012-2-09")
IOTA = ("Ióta Takarító Kft.", "7621 Pécs, Király utca 5.", "67890123-2-02")
KAPPA = ("Kappa Kereskedelmi Kft.", "8000 Székesfehérvár, Fő utca 1.", "78901234-2-07")
LAMBDA = ("Lambda Tervező Bt.", "3525 Miskolc, Széchenyi utca 20.", "89012345-1-05")
MU = ("Mű Kft.", "5000 Szolnok, Kossuth tér 2.", "90123456-2-16")
ZETA = ("Zéta Oktatás Kft.", "1051 Budapest, Nádor utca 8.", "13579246-2-41")


def hu_expected(
    issuer: tuple[str, str, str],
    number: str,
    issue: date | None,
    fulfillment: date | None,
    due: date | None,
    gross: Decimal | None,
    *,
    currency: str = "HUF",
    buyer: tuple[str, str, str] = OWN,
    direction: Literal["incoming", "outgoing"] | None = "incoming",
    issue_codes: frozenset[str] = frozenset(),
) -> Expected:
    return Expected(
        invoice_number=number,
        issuer_name=issuer[0],
        issuer_tax_id=issuer[2],
        buyer_name=buyer[0],
        buyer_tax_id=buyer[2],
        issue_date=issue,
        fulfillment_date=fulfillment,
        due_date=due,
        currency=currency,
        gross_amount=gross,
        direction=direction,
        issue_codes=issue_codes,
    )


SPECS: list[FixtureSpec] = [
    FixtureSpec("hu_table", HU_TABLE, HU_TABLE_EXPECTED),
    FixtureSpec("hu_table_resaved", HU_TABLE, HU_TABLE_EXPECTED),
    FixtureSpec(
        "hu_table_other_total",
        [hu_table_page("1 000 000 Ft", "270 000 Ft", "1 270 000 Ft")],
        replace(HU_TABLE_EXPECTED, gross_amount=Decimal("1270000")),
    ),
    FixtureSpec(
        "en_letterhead_billto",
        EN_LETTERHEAD_BILLTO,
        Expected(
            invoice_number="INV-10482",
            issuer_name="Brightline Software Inc.",
            issuer_tax_id="98-7654321",
            buyer_name=OWN_NAME,
            buyer_tax_id=OWN_EU_VAT,
            issue_date=d(2026, 3, 2),
            fulfillment_date=d(2026, 3, 2),
            due_date=d(2026, 4, 16),
            currency="USD",
            gross_amount=Decimal("2500.00"),
            direction="incoming",
        ),
    ),
    FixtureSpec(
        "de_erp",
        DE_ERP,
        Expected(
            invoice_number="RE-2026-0315",
            issuer_name="Kessler Industrietechnik GmbH",
            issuer_tax_id="DE234567891",
            buyer_name=OWN_NAME,
            buyer_tax_id=OWN_EU_VAT,
            issue_date=d(2026, 3, 5),
            fulfillment_date=d(2026, 2, 28),
            due_date=d(2026, 4, 4),
            currency="EUR",
            gross_amount=Decimal("1234.56"),
            direction="incoming",
        ),
    ),
    FixtureSpec(
        "fr_facture",
        FR_FACTURE,
        Expected(
            invoice_number="FC-2026-077",
            issuer_name="Clairval Études SARL",
            issuer_tax_id="FR 45 123 456 789",
            buyer_name=OWN_NAME,
            buyer_tax_id=OWN_EU_VAT,
            issue_date=d(2026, 3, 15),
            fulfillment_date=d(2026, 3, 13),
            due_date=d(2026, 4, 14),
            currency="EUR",
            gross_amount=Decimal("1234.56"),
            direction="incoming",
        ),
    ),
    FixtureSpec(
        "es_factura",
        ES_FACTURA,
        Expected(
            invoice_number="F-2026-0211",
            issuer_name="Talleres Montejo S.L.",
            issuer_tax_id="ESB87654321",
            buyer_name=OWN_NAME,
            buyer_tax_id=OWN_EU_VAT,
            issue_date=d(2026, 3, 10),
            fulfillment_date=d(2026, 3, 3),
            due_date=d(2026, 3, 25),
            currency="EUR",
            gross_amount=Decimal("2000.00"),
            direction="incoming",
        ),
    ),
    FixtureSpec(
        "it_fattura",
        IT_FATTURA,
        Expected(
            invoice_number="2026/118",
            issuer_name="Ventura Logistica S.r.l.",
            issuer_tax_id="IT09876543210",
            buyer_name=OWN_NAME,
            buyer_tax_id=OWN_EU_VAT,
            issue_date=d(2026, 3, 16),
            fulfillment_date=d(2026, 3, 13),
            due_date=d(2026, 4, 15),
            currency="EUR",
            gross_amount=Decimal("845.00"),
            direction="incoming",
        ),
    ),
    FixtureSpec(
        "pl_faktura",
        PL_FAKTURA,
        Expected(
            invoice_number="FV/2026/03/045",
            issuer_name="Odra Informatyka Sp. z o.o.",
            issuer_tax_id="PL5213456789",
            buyer_name=OWN_NAME,
            buyer_tax_id=OWN_EU_VAT,
            issue_date=d(2026, 3, 15),
            fulfillment_date=d(2026, 3, 15),
            due_date=d(2026, 3, 29),
            currency="PLN",
            gross_amount=Decimal("4000.00"),
            direction="incoming",
        ),
    ),
    FixtureSpec(
        "gb_buyer_first",
        GB_BUYER_FIRST,
        Expected(
            invoice_number="NW-2026-0031",
            issuer_name=OWN_NAME,
            issuer_tax_id=OWN_EU_VAT,
            buyer_name="Harbour Analytics Ltd.",
            buyer_tax_id="GB987654321",
            issue_date=d(2026, 3, 20),
            fulfillment_date=d(2026, 3, 20),
            due_date=d(2026, 4, 19),
            currency="GBP",
            gross_amount=Decimal("3200.00"),
            direction="outgoing",
        ),
    ),
    FixtureSpec(
        "bilingual_hu_en",
        BILINGUAL_HU_EN,
        Expected(
            invoice_number="NW-2026-0042",
            issuer_name=OWN_NAME,
            issuer_tax_id=OWN_EU_VAT,
            buyer_name="Alpenblick Handels GmbH",
            buyer_tax_id="ATU87654321",
            issue_date=d(2026, 3, 10),
            fulfillment_date=d(2026, 3, 10),
            due_date=d(2026, 3, 25),
            currency="EUR",
            gross_amount=Decimal("1500.00"),
            direction="outgoing",
        ),
    ),
    FixtureSpec(
        "multipage_total_page2",
        MULTIPAGE_TOTAL_PAGE2,
        hu_expected(DELTA, "DE-2026-00087", d(2026, 3, 5), d(2026, 3, 4), d(2026, 4, 4),
                    Decimal("1270000")),
    ),
    FixtureSpec(
        "huf_vat_line",
        hu_simple(
            issuer=EPSILON,
            number="EG-2026-019",
            dates=[
                ("Számla kelte:", "2026.03.12."),
                ("Teljesítés dátuma:", "2026.03.12."),
                ("Fizetési határidő:", "2026.03.27."),
            ],
            net="1 000,00 EUR",
            vat="270,00 EUR",
            gross="1 270,00 EUR",
            item="Gépészeti tervezés",
            extra_totals=[("ÁFA forintban:", "105 300 Ft")],
            notes=["Alkalmazott árfolyam: 1 EUR = 390,00 HUF"],
        ),
        hu_expected(EPSILON, "EG-2026-019", d(2026, 3, 12), d(2026, 3, 12), d(2026, 3, 27),
                    Decimal("1270.00"), currency="EUR",
                    issue_codes=frozenset({"huf_line_ignored"})),
    ),
    FixtureSpec(
        "credit_note",
        hu_simple(
            title="JÓVÁÍRÓ SZÁMLA",
            issuer=ALFA,
            number="ASZ-2026/0150",
            dates=[
                ("Számla kelte:", "2026.03.20."),
                ("Teljesítés dátuma:", "2026.03.20."),
                ("Fizetési határidő:", "2026.04.04."),
                ("Eredeti számla:", "ASZ-2026/0142"),
            ],
            net="-39 370 Ft",
            vat="-10 630 Ft",
            gross="-50 000 Ft",
            item="Jóváírás: kedvezmény",
        ),
        hu_expected(ALFA, "ASZ-2026/0150", d(2026, 3, 20), d(2026, 3, 20), d(2026, 4, 4),
                    Decimal("-50000"), issue_codes=frozenset({"credit_note"})),
    ),
    FixtureSpec(
        "proforma",
        hu_simple(
            title="DÍJBEKÉRŐ",
            number_label="Díjbekérő száma:",
            issuer=ZETA,
            number="DB-2026-0007",
            dates=[("Kelt:", "2026.03.02."), ("Fizetési határidő:", "2026.03.09.")],
            net="200 000 Ft",
            vat="54 000 Ft",
            gross="254 000 Ft",
            item="Vezetői tréning, előleg",
            notes=["Ez a díjbekérő nem számla. A számlát a befizetés után állítjuk ki."],
        ),
        hu_expected(ZETA, "DB-2026-0007", d(2026, 3, 2), None, d(2026, 3, 9),
                    Decimal("254000"), issue_codes=frozenset({"not_invoice"})),
    ),
    FixtureSpec(
        "no_fulfillment",
        hu_simple(
            issuer=ETA,
            number="EN-2026-033",
            dates=[("Számla kelte:", "2026.03.03."), ("Fizetési határidő:", "2026.03.18.")],
            net="50 000 Ft",
            vat="13 500 Ft",
            gross="63 500 Ft",
            item="Szórólapnyomtatás",
        ),
        hu_expected(ETA, "EN-2026-033", d(2026, 3, 3), None, d(2026, 3, 18),
                    Decimal("63500"), issue_codes=frozenset({"missing_field"})),
    ),
    FixtureSpec(
        "payment_terms",
        hu_simple(
            issuer=THETA,
            number="TF-2026-112",
            dates=[
                ("Számla kelte:", "2026.03.10."),
                ("Teljesítés dátuma:", "2026.03.10."),
                ("Fizetési feltétel:", "15 nap"),
            ],
            net="100 000 Ft",
            vat="27 000 Ft",
            gross="127 000 Ft",
            item="Szakfordítás",
        ),
        hu_expected(THETA, "TF-2026-112", d(2026, 3, 10), d(2026, 3, 10), d(2026, 3, 25),
                    Decimal("127000"), issue_codes=frozenset({"due_date_computed"})),
    ),
    FixtureSpec(
        "due_before_issue",
        hu_simple(
            issuer=IOTA,
            number="IT-2026-0045",
            dates=[
                ("Számla kelte:", "2026.03.20."),
                ("Teljesítés dátuma:", "2026.03.20."),
                ("Fizetési határidő:", "2026.03.05."),
            ],
            net="30 000 Ft",
            vat="8 100 Ft",
            gross="38 100 Ft",
            item="Irodatakarítás, március",
        ),
        hu_expected(IOTA, "IT-2026-0045", d(2026, 3, 20), d(2026, 3, 20), d(2026, 3, 5),
                    Decimal("38100"), issue_codes=frozenset({"due_date_before_issue"})),
    ),
    FixtureSpec(
        "conflicting_totals",
        hu_simple(
            issuer=KAPPA,
            number="KK-2026-0901",
            dates=[
                ("Számla kelte:", "2026.03.11."),
                ("Teljesítés dátuma:", "2026.03.11."),
                ("Fizetési határidő:", "2026.03.26."),
            ],
            net="100 000 Ft",
            vat="27 000 Ft",
            gross="135 000 Ft",
            item="Irodaszerek",
            extra_totals=[("Fizetendő:", "140 000 Ft")],
        ),
        hu_expected(KAPPA, "KK-2026-0901", d(2026, 3, 11), d(2026, 3, 11), d(2026, 3, 26),
                    None, issue_codes=frozenset({"ambiguous_field"})),
    ),
    FixtureSpec(
        "not_ours",
        hu_simple(
            issuer=LAMBDA,
            buyer=MU,
            number="LT-2026-0008",
            dates=[
                ("Számla kelte:", "2026.03.04."),
                ("Teljesítés dátuma:", "2026.03.04."),
                ("Fizetési határidő:", "2026.03.19."),
            ],
            net="80 000 Ft",
            vat="21 600 Ft",
            gross="101 600 Ft",
            item="Épületgépészeti terv",
        ),
        hu_expected(LAMBDA, "LT-2026-0008", d(2026, 3, 4), d(2026, 3, 4), d(2026, 3, 19),
                    Decimal("101600"), buyer=MU, direction=None,
                    issue_codes=frozenset({"own_company_missing"})),
    ),
    # Unreadable files: make_pdfs builds these by name; there is nothing to extract.
    FixtureSpec("no_text", [[]], None),
    FixtureSpec("encrypted", HU_TABLE, None),
    FixtureSpec("corrupt", HU_TABLE, None),
    FixtureSpec("not_a_pdf", [], None),
]
