from datetime import date
from decimal import Decimal

import pytest

from app.extraction.normalize.currency import parse_currency
from app.extraction.normalize.dates import DateOrder, detect_date_order, parse_date
from app.extraction.normalize.numbers import NumberStyle, detect_number_style, parse_amount


@pytest.mark.parametrize(
    "raw,style,expected",
    [
        ("1 234,56", "comma_decimal", Decimal("1234.56")),
        ("1.234,56", "comma_decimal", Decimal("1234.56")),
        ("1,234.56", "dot_decimal", Decimal("1234.56")),
        ("1.493,78", "comma_decimal", Decimal("1493.78")),
        ("1 234,56", "comma_decimal", Decimal("1234.56")),
        ("1 234,56 €", "comma_decimal", Decimal("1234.56")),
        ("€ 2,767.53", "dot_decimal", Decimal("2767.53")),
        ("121 158 Ft", None, Decimal("121158")),
        ("-50 000 Ft", None, Decimal("-50000")),
        ("(250.00)", "dot_decimal", Decimal("-250.00")),
        ("1.234", None, Decimal("1234")),
        ("abc", None, None),
    ],
)
def test_parse_amount(raw: str, style: NumberStyle | None, expected: Decimal | None) -> None:
    assert parse_amount(raw, style) == expected


def test_detect_number_style() -> None:
    assert detect_number_style(["1.234", "1.234,56"]) == "comma_decimal"
    assert detect_number_style(["1,234.56", "12.50"]) == "dot_decimal"
    assert detect_number_style(["1.234", "5.000"]) is None


@pytest.mark.parametrize(
    "raw,order,expected",
    [
        ("2026.03.15.", None, date(2026, 3, 15)),
        ("2026. március 15.", None, date(2026, 3, 15)),
        ("2026-03-15", None, date(2026, 3, 15)),
        ("15.03.2026", "DMY", date(2026, 3, 15)),
        ("15/03/2026", None, date(2026, 3, 15)),
        ("03/15/2026", None, date(2026, 3, 15)),
        ("04/03/2026", "MDY", date(2026, 4, 3)),
        ("15 mars 2026", None, date(2026, 3, 15)),
        ("13 mars 2026", None, date(2026, 3, 13)),
        ("1er février 2026", None, date(2026, 2, 1)),
        ("March 15, 2026", None, date(2026, 3, 15)),
        ("15th March 2026", None, date(2026, 3, 15)),
        ("15. März 2026", None, date(2026, 3, 15)),
        ("15 de marzo de 2026", None, date(2026, 3, 15)),
        ("15 marzo 2026", None, date(2026, 3, 15)),
        ("15 marca 2026", None, date(2026, 3, 15)),
        ("04/03/2026", None, None),
        ("31.02.2026", "DMY", None),
    ],
)
def test_parse_date(raw: str, order: DateOrder | None, expected: date | None) -> None:
    assert parse_date(raw, order) == expected


def test_detect_date_order() -> None:
    assert detect_date_order(["03/04/2026", "25/04/2026"]) == "DMY"
    assert detect_date_order(["04/25/2026", "04/03/2026"]) == "MDY"
    assert detect_date_order(["03/04/2026"]) is None
    assert detect_date_order(["2026.03.04."]) == "YMD"


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("Ft", "HUF"),
        ("HUF", "HUF"),
        ("€", "EUR"),
        ("EUR", "EUR"),
        ("$", "USD"),
        ("US$", "USD"),
        ("£", "GBP"),
        ("zł", "PLN"),
        ("PLN", "PLN"),
        ("CHF", "CHF"),
        ("XYZ", None),
        ("Total", None),
    ],
)
def test_parse_currency(raw: str, expected: str | None) -> None:
    assert parse_currency(raw) == expected
