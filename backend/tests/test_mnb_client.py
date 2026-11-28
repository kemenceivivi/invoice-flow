from collections.abc import Callable
from datetime import date
from decimal import Decimal
from pathlib import Path

import httpx
import pytest

from app.fx.mnb_client import MnbClient, MnbError


def client(handler: Callable[[httpx.Request], httpx.Response]) -> MnbClient:
    return MnbClient(
        "http://www.mnb.hu/arfolyamok.asmx", 5, httpx.MockTransport(handler), retries=2
    )


def fixture(name: str) -> bytes:
    return (Path(__file__).parent / "fixtures" / "mnb" / name).read_bytes()


def test_request_shape_and_parsing() -> None:
    seen: list[httpx.Request] = []

    def h(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        return httpx.Response(200, content=fixture("rates_2026_03.xml"))

    rates = client(h).get_rates("EUR", date(2026, 3, 1), date(2026, 3, 31))
    req = seen[0]
    assert req.method == "POST" and req.url.scheme == "http"
    assert (
        req.headers["SOAPAction"]
        == '"http://www.mnb.hu/webservices/MNBArfolyamServiceSoap/GetExchangeRates"'
    )
    assert b"<web:startDate>2026-03-01</web:startDate>" in req.content
    assert b"<web:currencyNames>EUR</web:currencyNames>" in req.content
    assert rates and all(
        r.currency == "EUR" and r.unit == 1 and isinstance(r.rate, Decimal) for r in rates
    )
    assert all(r.day.weekday() < 5 for r in rates)


def test_unit_is_read_not_assumed() -> None:
    [r] = client(lambda _: httpx.Response(200, content=fixture("rates_jpy_unit100.xml"))).get_rates(
        "JPY", date(2026, 3, 2), date(2026, 3, 2)
    )
    assert (r.unit, r.rate) == (100, Decimal("245.12"))


def test_soap_fault_raises() -> None:
    with pytest.raises(MnbError):
        client(lambda _: httpx.Response(500, content=fixture("fault.xml"))).get_rates(
            "EUR", date(2026, 3, 1), date(2026, 3, 2)
        )


def test_network_error_retried_then_raises() -> None:
    calls = 0

    def h(req: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        raise httpx.ConnectError("down")

    with pytest.raises(MnbError):
        client(h).get_rates("EUR", date(2026, 3, 1), date(2026, 3, 2))
    assert calls == 3


def _soap(operation: str, inner: str) -> bytes:
    escaped = inner.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return (
        '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body>'
        f'<{operation}Response xmlns="http://www.mnb.hu/webservices/">'
        f"<{operation}Result>{escaped}</{operation}Result></{operation}Response>"
        "</s:Body></s:Envelope>"
    ).encode()


def test_missing_unit_is_looked_up() -> None:
    def h(req: httpx.Request) -> httpx.Response:
        if "GetCurrencyUnits" in req.headers["SOAPAction"]:
            units = (
                '<MNBCurrencyUnits><Units><Unit curr="JPY">100</Unit></Units></MNBCurrencyUnits>'
            )
            return httpx.Response(200, content=_soap("GetCurrencyUnits", units))
        rates = (
            '<MNBExchangeRates><Day date="2026-03-02"><Rate curr="JPY">245,12</Rate></Day>'
            "</MNBExchangeRates>"
        )
        return httpx.Response(200, content=_soap("GetExchangeRates", rates))

    [r] = client(h).get_rates("JPY", date(2026, 3, 2), date(2026, 3, 2))
    assert r.unit == 100


def test_currencies_and_date_interval() -> None:
    def h(req: httpx.Request) -> httpx.Response:
        if "GetCurrencies" in req.headers["SOAPAction"]:
            inner = (
                "<MNBCurrencies><Currencies><Curr>EUR</Curr><Curr>JPY</Curr></Currencies>"
                "</MNBCurrencies>"
            )
            return httpx.Response(200, content=_soap("GetCurrencies", inner))
        inner = (
            '<MNBStoredInterval><DateInterval startdate="1949-01-03" enddate="2026-11-27" />'
            "</MNBStoredInterval>"
        )
        return httpx.Response(200, content=_soap("GetDateInterval", inner))

    c = client(h)
    assert c.get_currencies() == {"EUR", "JPY"}
    assert c.get_date_interval().end == date(2026, 11, 27)
