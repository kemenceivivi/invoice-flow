"""SOAP client for the MNB exchange rate service (http only, escaped inner XML)."""

import xml.etree.ElementTree as ET
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Protocol
from xml.sax.saxutils import escape

import httpx

from app.fx.rates import DateRange, Rate

NAMESPACE = "http://www.mnb.hu/webservices/"
SOAP_ACTION = "http://www.mnb.hu/webservices/MNBArfolyamServiceSoap/{operation}"
_ENVELOPE = (
    '<?xml version="1.0" encoding="utf-8"?>'
    '<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/" '
    'xmlns:web="http://www.mnb.hu/webservices/">'
    "<soap:Body>{body}</soap:Body></soap:Envelope>"
)


class MnbError(Exception):
    """The MNB service could not be reached or gave no usable answer."""


class MnbApi(Protocol):
    def get_rates(self, currency: str, start: date, end: date) -> list[Rate]: ...

    def get_currencies(self) -> set[str]: ...

    def get_date_interval(self) -> DateRange: ...


class _Retryable(Exception):
    pass


def _element(name: str, value: str) -> str:
    return f"<web:{name}>{escape(value)}</web:{name}>"


class MnbClient:
    def __init__(
        self,
        url: str,
        timeout_s: float,
        transport: httpx.BaseTransport | None = None,
        retries: int = 2,
    ) -> None:
        self.url = url
        self.timeout_s = timeout_s
        self.transport = transport
        self.retries = retries

    # --- operations -------------------------------------------------------------------------

    def get_rates(self, currency: str, start: date, end: date) -> list[Rate]:
        body = (
            "<web:GetExchangeRates>"
            + _element("startDate", start.isoformat())
            + _element("endDate", end.isoformat())
            + _element("currencyNames", currency)
            + "</web:GetExchangeRates>"
        )
        root = self._call("GetExchangeRates", body)
        rates: list[Rate] = []
        missing_unit = False
        for day in root.iter("Day"):
            for rate in day.iter("Rate"):
                if rate.get("curr") != currency or not (rate.text or "").strip():
                    continue
                unit = rate.get("unit")
                missing_unit = missing_unit or unit is None
                rates.append(
                    Rate(
                        currency=currency,
                        day=_parse_day(day.get("date")),
                        rate=_parse_decimal(rate.text or ""),
                        unit=int(unit) if unit else 0,
                    )
                )
        if missing_unit:
            unit_value = self.get_currency_units([currency]).get(currency, 1)
            rates = [
                r if r.unit else Rate(r.currency, r.day, r.rate, unit_value) for r in rates
            ]
        return sorted(rates, key=lambda r: r.day)

    def get_currency_units(self, currencies: list[str]) -> dict[str, int]:
        body = (
            "<web:GetCurrencyUnits>"
            + _element("currencyNames", ",".join(currencies))
            + "</web:GetCurrencyUnits>"
        )
        root = self._call("GetCurrencyUnits", body)
        return {
            u.get("curr", ""): int((u.text or "1").strip())
            for u in root.iter("Unit")
            if u.get("curr")
        }

    def get_currencies(self) -> set[str]:
        root = self._call("GetCurrencies", "<web:GetCurrencies/>")
        return {(c.text or "").strip() for c in root.iter("Curr") if (c.text or "").strip()}

    def get_date_interval(self) -> DateRange:
        root = self._call("GetDateInterval", "<web:GetDateInterval/>")
        interval = next(root.iter("DateInterval"), None)
        if interval is None:
            raise MnbError("Az MNB nem adott lekérdezhető időszakot.")
        start, end = interval.get("startdate"), interval.get("enddate")
        return DateRange(_parse_day(start), _parse_day(end))

    # --- transport --------------------------------------------------------------------------

    def _call(self, operation: str, body: str) -> ET.Element:
        """POST one operation and return the parsed inner XML of its *Result element."""
        last: Exception | None = None
        for _ in range(self.retries + 1):
            try:
                return self._attempt(operation, body)
            except _Retryable as exc:
                last = exc
        raise MnbError(f"Az MNB-árfolyam nem érhető el ({operation}): {last}") from last

    def _attempt(self, operation: str, body: str) -> ET.Element:
        headers = {
            "Content-Type": "text/xml; charset=utf-8",
            "SOAPAction": f'"{SOAP_ACTION.format(operation=operation)}"',
        }
        try:
            with httpx.Client(transport=self.transport, timeout=self.timeout_s) as http:
                response = http.post(
                    self.url, content=_ENVELOPE.format(body=body).encode(), headers=headers
                )
        except httpx.HTTPError as exc:
            raise _Retryable(repr(exc)) from exc
        if response.status_code >= 500:
            raise _Retryable(f"HTTP {response.status_code}")
        if response.status_code != 200:
            raise MnbError(f"Az MNB HTTP {response.status_code} választ adott ({operation}).")
        try:
            outer = ET.fromstring(response.content)
            result = next(outer.iter(f"{{{NAMESPACE}}}{operation}Result"), None)
            if result is None or not (result.text or "").strip():
                raise _Retryable("missing result")
            return ET.fromstring(result.text or "")
        except ET.ParseError as exc:
            raise _Retryable(f"unparseable XML: {exc}") from exc


def _parse_day(raw: str | None) -> date:
    try:
        return date.fromisoformat(raw or "")
    except ValueError as exc:
        raise MnbError(f"Az MNB hibás dátumot adott: {raw!r}") from exc


def _parse_decimal(raw: str) -> Decimal:
    try:
        return Decimal(raw.strip().replace(",", "."))
    except InvalidOperation as exc:
        raise MnbError(f"Az MNB hibás árfolyamot adott: {raw!r}") from exc
