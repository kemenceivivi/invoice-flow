# InvoiceFlow – implementációs terv

> **For agentic workers:** a tervet a `/efficient-implementation <szakasz>` skill hajtja végre, a `superpowers:executing-plans` skill szerint, közvetlen implementációval, agent nélkül. A lépések jelölőnégyzetesek (`- [ ]`), a teljesített lépés `- [x]`.
> **Ebben a projektben:** a munka öt szakaszban halad, egy prompt egy szakaszt hajt végre. A szakasz végén futtasd le a szakasz-ellenőrzést, írd le az eredményét, és állj meg; a következő szakaszt a felhasználó indítja. A commitot a felhasználó végzi. A „Commit-pont” lépésnél állj meg, foglald össze a változást, és add meg a javasolt commitüzenetet.

**Cél:** Dockerben futó webalkalmazás, amely a feltöltött PDF-számlákból kinyeri a mezőket, MNB-árfolyammal forintra vált, és fizetési határidő szerinti diagramot, partnerösszesítőt és számlalistát mutat.

**Architektúra:** Egy FastAPI-folyamat szolgálja ki az API-t, a lefordított React-frontendet és a háttérfeldolgozót. A kinyerés szabályalapú, LLM-tartalékkal. A tiszta logika (`pdf/`, `extraction/`, `domain/`, `fx/rates.py`, `report/`) adatbázis és hálózat nélkül tesztelhető. A tartós adat (SQLite, PDF-ek) a `/data` volume-on van.

**Tech stack:** Python 3.12, FastAPI, SQLAlchemy 2, pdfplumber, httpx, reportlab (csak teszt), React 19 + Vite + TypeScript, Recharts.

**Spec:** [docs/FELADAT.md](docs/FELADAT.md), [PLAN.md](PLAN.md), [ARCHITECTURE.md](ARCHITECTURE.md). A terv ezekre épít, és nem ismétli őket. Ha egy lépés egy fejezetre hivatkozik, olvasd el.

## Global Constraints

- A mi cégünk: `Nordwind Solutions Kft.`, `Infopark sétány 7., 1117 Budapest`, adószám `26481937-2-43`, közösségi adószám `HU26481937`.
- Irány: kimenő, ha a mi cégünk a kiállító; bejövő, ha a vevő. Partner a másik fél.
- MNB: végpont `http://www.mnb.hu/arfolyamok.asmx` (csak http-n), névtér `http://www.mnb.hu/webservices/`, SOAPAction `"http://www.mnb.hu/webservices/MNBArfolyamServiceSoap/GetExchangeRates"`. A `GetExchangeRatesResult` escape-elt XML, tizedesvesszővel, `unit` attribútummal (ne feltételezd, hogy 1).
- Árfolyamnap: a teljesítés napja, ha nincs jegyzés, az utolsó azt megelőző. A lekért árfolyamot tároljuk, egy nap/deviza párt nem kérdezünk le kétszer.
- Kerekítés: számlánként egész forintra, `ROUND_HALF_UP`, összesítés utána.
- Diagram: X a fizetési határidő hónapja `ÉÉÉÉ-HH`, folyamatosan a legkorábbitól a legkésőbbiig, üres hónap 0. Y bruttó HUF. Két vonal: bejövő, kimenő. Jelmagyarázat, tengelyfeliratok, ezres tagolás.
- Partnertábla: oszlopok a partnerek (a mi cégünk nem), sorok `Össz bejövő`, `Össz kimenő`, hiányzó irány `0`, egy cég adószám szerint egy oszlop.
- Számlalista: kinyert mezők, eredeti összeg és pénznem, MNB-árfolyam és dátuma, forintösszeg.
- Indítás: `docker compose up --build`, URL `http://localhost:8080`. Dockeren kívül nem kell semmi.
- LLM: `OPENROUTER_API_KEY`, `OPENROUTER_MODEL` (alapértelmezés `google/gemini-2.5-flash`). A kulcs nem kerül a repóba, `.env.example` kulcs nélkül, kulcs nélkül is elindul.
- Ne építs fájlnévre. A 100 mintára bedrótozott megoldás tilos.
- Feltöltés: egyszerre több PDF (a teljes 100 is), ismételt feltöltés nem duplikál, frissítés után megmarad, hibás fájl nem állítja le a többit.
- Pénz `Decimal`, forint `int`. Felület és hibaüzenetek magyarul, számformátum `1 234 567 Ft`.
- Kötelező tesztek: adatkinyerés, árfolyam-kiválasztás, aggregálás.
- Kódstílus: `ruff` (sorhossz 100), `mypy --strict` az `app` csomagra.

## Review Focus

1. **A teljes 100-as csomag egyetlen feltöltési kérésben.** Elvárt: `202`, mind a 100 fájl átvéve, a kérés nem vár a feldolgozásra. Teszt: 19. feladat, `test_upload_many_files_in_one_request`.
2. **Ugyanaz a fájl kétszer egy kérésben, illetve ugyanaz a számla két eltérő fájlban, párhuzamos feldolgozással.** Elvárt: egy dokumentum, illetve egy számla és egy `duplicate`. Teszt: 19. feladat, `test_same_file_twice_in_one_request`; 16. feladat, `test_same_invoice_two_files_concurrently`.
3. **Konténer-újraindítás feldolgozás közben.** Elvárt: a `processing` tétel `error` lesz `interrupted` kóddal, újrapróbálható; a `queued` tétel magától folytatódik. Teszt: 18. feladat, `test_recover_on_startup`.
4. **Többoldalas számla: az 1. oldalon részösszeg vagy áthozat, a végösszeg a 2. oldalon; kétnyelvű számlán minden címke kétszer.** Elvárt: a 2. oldali fizetendő összeg, ugyanaz az érték egynek számít. Teszt: 8. feladat, `test_gross_on_second_page_ignores_carried_forward` és `test_bilingual_equal_values_merge`.
5. **MNB-kiesés feltöltéskor, majd helyreállás.** Elvárt: `waiting_fx`, utána `completed` újrakinyerés nélkül, a már lekért napot nem kérjük le újra. Teszt: 17. feladat, `test_mnb_outage_then_recovery`.

## Szakaszok

| # | Szakasz | Feladatok | Szakasz-ellenőrzés |
|---|---|---|---|
| 1 | Alapok: konfiguráció, normalizálás, PDF-olvasás | 1–4 | `pytest` zöld; a `python -m app.pdf.text` bármelyik valódi számla sorait kiírja |
| 2 | Szabályalapú kinyerés, ellenőrzés, irány | 5–11 | A fixtúrák és a 16 referencia regressziós tesztje; diagnosztika a 100 számlán |
| 3 | MNB-árfolyam és aggregálás | 12–14 | `pytest` rögzített MNB-válasszal; a 16 referencia forintösszege valódi MNB-árfolyammal |
| 4 | Tartós feldolgozás és API | 15–20 | `pytest`; a 100 PDF feltöltése `curl`-lel a helyben futó backendre, a kimutatás és a lista JSON-ja |
| 5 | Felület, LLM-tartalék, Docker, README | 21–25 | `docker compose up --build`, a 100 számla a böngészőből, összevetés a referenciával |

Minden szakasz önmagában is működő, tesztelt állapotban zárul. Egy szakaszon belül a feladatok sorrendje kötött, a szakaszok közötti függőséget az Interfaces blokkok rögzítik.

---

## Fájlszerkezet

A PLAN.md 3. fejezete és az ARCHITECTURE.md 2. fejezete érvényes. Ez a terv a következő fájlokat teszi hozzá:

| Fájl | Felelősség |
|---|---|
| `app/extraction/locate.py` | Érték keresése egy címke mellett vagy alatt (a `rules.py` kisebb maradjon) |
| `app/extraction/parties.py` | Kiállító és vevő blokkja, neve, adószáma |
| `app/extraction/amounts.py` | Pénznem, bruttó, nettó, ÁFA, bizonylattípus |
| `app/extraction/normalize/{numbers,dates,currency,tax_ids}.py` | Normalizálás |
| `app/processing/fx_stage.py` | Az FX-szakasz (ARCHITECTURE.md 4.); a `queue.py` csak indítja |
| `tests/pdf_builder.py` | `PdfText` összeállítása kézzel megadott sorokból, PDF nélkül |
| `tests/fixtures/specs.py`, `tests/fixtures/make_pdfs.py`, `tests/fixtures/pdf/*.pdf` | Generált teszt-PDF-ek és a hozzájuk kézzel megadott elvárt értékek |
| `tests/fixtures/mnb/*.xml`, `tests/fixtures/llm/*.json` | Rögzített válaszok |

---

## 1. szakasz: Alapok – konfiguráció, normalizálás, PDF-olvasás

Eredmény: beállítások és alkalmazásgyár, a normalizálók, a PDF-olvasó és a generált teszt-PDF-ek. Erre épül minden további szakasz.

### Task 1: Konfiguráció, függőségek, alkalmazásgyár

**Files:**
- Create: `backend/app/config.py`, `.env.example`, `backend/tests/test_config.py`
- Modify: `backend/pyproject.toml`, `backend/app/main.py`, `backend/tests/test_health.py`, `docker-compose.yml`

**Interfaces:**
- Produces: `@dataclass(frozen=True) Settings` mezői: `database_path: Path`, `files_dir: Path`, `static_dir: Path`, `openrouter_api_key: str`, `openrouter_model: str`, `llm_base_url: str`, `llm_timeout_s: float`, `mnb_url: str`, `mnb_timeout_s: float`, `worker_concurrency: int`, `max_upload_mb: int`, valamint `llm_enabled` property (`bool(openrouter_api_key.strip())`). `load_settings(env: Mapping[str, str] = os.environ) -> Settings`. A `main.py` `create_app(settings: Settings) -> FastAPI` függvényt kap, a modulszintű `app = create_app(load_settings())` marad. A health a `settings.database_path`-t használja.

- [x] **Step 1: Fejlesztői környezet.** `cd backend && /opt/homebrew/bin/python3.12 -m venv .venv && .venv/bin/pip install -e '.[dev]'`. Elvárt: a meglévő `test_health.py` átmegy.
- [x] **Step 2: Függőségek a `pyproject.toml`-ba.** Futásidő: `pdfplumber>=0.11`, `sqlalchemy>=2.0`, `httpx>=0.28` (a dev listából áttéve), `python-multipart>=0.0.20`. Dev: `reportlab>=4.2`. Mypy override: `ignore_missing_imports = true` a `pdfplumber.*`, `pdfminer.*`, `reportlab.*` modulokra.
- [x] **Step 3: A hibás teszt megírása**

```python
def test_defaults_match_architecture() -> None:
    s = load_settings({})
    assert s.database_path == Path("/data/invoiceflow.db")
    assert s.files_dir == Path("/data/files")
    assert s.openrouter_model == "google/gemini-2.5-flash"
    assert s.llm_base_url == "https://openrouter.ai/api/v1"
    assert s.mnb_url == "http://www.mnb.hu/arfolyamok.asmx"
    assert (s.llm_timeout_s, s.mnb_timeout_s, s.worker_concurrency, s.max_upload_mb) == (60, 15, 3, 20)
    assert s.llm_enabled is False

def test_llm_enabled_with_key_and_overrides() -> None:
    s = load_settings({"OPENROUTER_API_KEY": "k", "OPENROUTER_MODEL": "x/y", "WORKER_CONCURRENCY": "5"})
    assert s.llm_enabled and s.openrouter_model == "x/y" and s.worker_concurrency == 5

def test_blank_key_disables_llm() -> None:
    assert load_settings({"OPENROUTER_API_KEY": "  "}).llm_enabled is False
```

A `test_health.py` a `create_app(replace(load_settings({}), database_path=tmp_path / "test.db"))` alkalmazást hívja, monkeypatch nélkül.

- [x] **Step 4: Futtatás.** `.venv/bin/pytest tests/test_config.py -v`. Elvárt: FAIL (`ModuleNotFoundError: app.config`).
- [x] **Step 5: `config.py` és `create_app` megírása.** A változónevek és az alapértelmezések az ARCHITECTURE.md 8. fejezetéből jönnek. A `create_app` egyelőre csak a health-et és a statikus mountot regisztrálja.
- [x] **Step 6: `.env.example`** a 8. fejezet összes változójával, `OPENROUTER_API_KEY=` üresen. `docker-compose.yml`: `env_file: [{path: .env, required: false}]`.
- [x] **Step 7: Ellenőrzés.** `.venv/bin/pytest && .venv/bin/ruff check . && .venv/bin/mypy`. Elvárt: minden zöld.
- [x] **Step 8: Commit-pont.** `chore: add settings, app factory and runtime dependencies`

---

### Task 2: Szám-, dátum- és pénznem-normalizálás

**Files:**
- Create: `backend/app/extraction/__init__.py`, `backend/app/extraction/normalize/{__init__,numbers,dates,currency}.py`, `backend/tests/test_normalize.py`

**Interfaces:**
- Produces:
  - `NumberStyle = Literal["comma_decimal", "dot_decimal"]`; `detect_number_style(tokens: Iterable[str]) -> NumberStyle | None`; `parse_amount(raw: str, style: NumberStyle | None) -> Decimal | None`; `find_amounts(text: str) -> list[str]` (nyers összegrészletek).
  - `DateOrder = Literal["DMY", "MDY", "YMD"]`; `detect_date_order(tokens: Iterable[str]) -> DateOrder | None`; `parse_date(raw: str, order: DateOrder | None) -> date | None`; `find_dates(text: str) -> list[str]`.
  - `parse_currency(raw: str) -> str | None` (ISO 4217); `find_currencies(text: str) -> list[str]`; `ISO_CURRENCIES: frozenset[str]` (a gyakori kódok, köztük a HUF, EUR, USD, GBP, PLN, CHF, CZK, RON, SEK, NOK, DKK, JPY, CAD, AUD).

- [x] **Step 1: A hibás tesztek megírása**

```python
@pytest.mark.parametrize("raw,style,expected", [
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
])
def test_parse_amount(raw: str, style: NumberStyle | None, expected: Decimal | None) -> None:
    assert parse_amount(raw, style) == expected

def test_detect_number_style() -> None:
    assert detect_number_style(["1.234", "1.234,56"]) == "comma_decimal"
    assert detect_number_style(["1,234.56", "12.50"]) == "dot_decimal"
    assert detect_number_style(["1.234", "5.000"]) is None

@pytest.mark.parametrize("raw,order,expected", [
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
])
def test_parse_date(raw: str, order: DateOrder | None, expected: date | None) -> None:
    assert parse_date(raw, order) == expected

def test_detect_date_order() -> None:
    assert detect_date_order(["03/04/2026", "25/04/2026"]) == "DMY"
    assert detect_date_order(["04/25/2026", "04/03/2026"]) == "MDY"
    assert detect_date_order(["03/04/2026"]) is None
    assert detect_date_order(["2026.03.04."]) == "YMD"

@pytest.mark.parametrize("raw,expected", [
    ("Ft", "HUF"), ("HUF", "HUF"), ("€", "EUR"), ("EUR", "EUR"), ("$", "USD"), ("US$", "USD"),
    ("£", "GBP"), ("zł", "PLN"), ("PLN", "PLN"), ("CHF", "CHF"), ("XYZ", None), ("Total", None),
])
def test_parse_currency(raw: str, expected: str | None) -> None:
    assert parse_currency(raw) == expected
```

- [x] **Step 2: Futtatás.** `.venv/bin/pytest tests/test_normalize.py -v`. Elvárt: FAIL, importhiba.
- [x] **Step 3: Megvalósítás.** Ahol a teszt nem dönt, ezek a szabályok:
  - **Döntő szám:** mindkét elválasztót tartalmazza (az utolsó a tizedesjel), vagy egyetlen elválasztója után nem pontosan 3 számjegy áll. A stílust a döntő számok többsége adja. Ha nincs döntő szám, a 3 jegyű csoport ezres tagolás.
  - **Ezres tagolás:** szóköz, NBSP (` `) és keskeny NBSP (` `) lehet. Negatív: kezdő `-`, záró `-` vagy zárójel.
  - **Hónapnevek:** a hét nyelv teljes és rövidített alakjai, ékezettel és anélkül. A lengyel birtokos eset is (`marca`, `kwietnia`).
  - **Dátumsorrend:** `DMY` vagy `MDY` akkor döntő, ha valamelyik rész 12-nél nagyobb. Ha nem az, `parse_date(order=None)` eredménye `None`.
- [x] **Step 4: Futtatás.** Ugyanaz a parancs. Elvárt: PASS.
- [x] **Step 5: Commit-pont.** `feat: normalize amounts, dates and currencies across languages`

---

### Task 3: Adószámok, partnerkulcs, a mi cégünk

**Files:**
- Create: `backend/app/extraction/normalize/tax_ids.py`, `backend/app/domain/{__init__,partners,company}.py`, `backend/tests/test_tax_ids.py`

**Interfaces:**
- Produces:
  - `find_tax_ids(text: str) -> list[str]`: nyers jelöltek a szöveg sorrendjében.
  - `@dataclass(frozen=True) TaxKey(key: str, country: str, kind: Literal["hu", "eu_vat", "other"])`; `tax_key(raw: str, country_hint: str | None = None) -> TaxKey | None`.
  - `company.py`: `OWN_NAME`, `OWN_ADDRESS`, `OWN_TAX_ID`, `OWN_EU_VAT`, `OWN_TAX_KEY = "HU26481937"`; `is_own_tax_key(k: TaxKey | None) -> bool`; `is_own_name(name: str) -> bool`; `own_company_mentioned(text: str) -> bool`.

- [x] **Step 1: A hibás tesztek megírása** (kitalált külföldi adószámokkal, CLAUDE.md)

```python
def test_hungarian_forms_share_one_key() -> None:
    expected = TaxKey("HU26481937", "HU", "hu")
    assert tax_key("26481937-2-43") == tax_key("HU26481937") == tax_key("HU 26481937") == expected

@pytest.mark.parametrize("raw,hint,expected", [
    ("DE123456789", None, TaxKey("DE123456789", "DE", "eu_vat")),
    ("ATU12345678", None, TaxKey("ATU12345678", "AT", "eu_vat")),
    ("FR 12 345 678 901", None, TaxKey("FR12345678901", "FR", "eu_vat")),
    ("ESB12345678", None, TaxKey("ESB12345678", "ES", "eu_vat")),
    ("IT01234567890", None, TaxKey("IT01234567890", "IT", "eu_vat")),
    ("PL1234567890", None, TaxKey("PL1234567890", "PL", "eu_vat")),
    ("123-456-78-90", "PL", TaxKey("PL1234567890", "PL", "eu_vat")),
    ("GB123456789", None, TaxKey("GB123456789", "GB", "other")),
    ("12-3456789", None, TaxKey("123456789", "", "other")),
    ("12-3456789", "US", TaxKey("US123456789", "US", "other")),
    ("hello", None, None),
])
def test_tax_key(raw: str, hint: str | None, expected: TaxKey | None) -> None:
    assert tax_key(raw, hint) == expected

def test_find_tax_ids_in_text() -> None:
    text = "Adószám: 12345678-2-41  Közösségi adószám: HU12345678\nVAT: DE123456789, EIN 12-3456789"
    assert find_tax_ids(text) == ["12345678-2-41", "HU12345678", "DE123456789", "12-3456789"]

def test_own_company_recognition() -> None:
    assert is_own_tax_key(tax_key("HU26481937"))
    assert is_own_name("NORDWIND SOLUTIONS KFT.") and is_own_name("Nordwind Solutions Kft")
    assert not is_own_name("Nordwind Logistics Kft.")
    assert own_company_mentioned("Vevő: Nordwind Solutions Kft. Adószám: 26481937-2-43")
```

- [x] **Step 2: Futtatás.** `.venv/bin/pytest tests/test_tax_ids.py -v`. Elvárt: FAIL.
- [x] **Step 3: Megvalósítás.**
  - A magyar belföldi forma `\d{8}-\d-\d{2}`, a kulcs a törzsszám `HU` előtaggal.
  - A közösségi forma az EU-tagállamok előtagjával (`EL` és `XI` is), szóközök, pontok és kötőjelek nélkül.
  - A `GB` kód `other`, országgal együtt.
  - Előtag nélküli, nem magyar formánál a kulcs a számjegyek sora; ha van `country_hint`, elé kerül, és EU-országnál `eu_vat` lesz.
  - Az `is_own_name` kisbetűsít, elhagyja az írásjeleket és a cégformát (`kft`, `zrt`, `ltd`, `gmbh`, `sa`, `sarl`, `srl`, `sp z o o`), majd pontos egyezést néz.
- [x] **Step 4: Futtatás.** Elvárt: PASS.
- [x] **Step 5: Commit-pont.** `feat: normalize tax ids into partner keys and recognize own company`

---

### Task 4: PDF olvasása és a generált teszt-PDF-ek

**Files:**
- Create: `backend/app/pdf/{__init__,text}.py`, `backend/app/extraction/schema.py`, `backend/tests/pdf_builder.py`, `backend/tests/fixtures/{__init__,specs,make_pdfs}.py`, `backend/tests/fixtures/pdf/*.pdf`, `backend/tests/test_pdf_text.py`

**Interfaces:**
- Produces:
  - `pdf/text.py`:
    - `Segment(text: str, x0: float, x1: float)`;
    - `Line(id: str, page: int, top: float, bottom: float, x0: float, x1: float, segments: tuple[Segment, ...])` és `text` property (a szegmensek szóközzel összefűzve);
    - `Page(number: int, width: float, height: float, lines: tuple[Line, ...])`;
    - `PdfText(pages: tuple[Page, ...])` ezekkel a metódusokkal: `lines() -> Iterator[Line]`, `line(line_id: str) -> Line | None`, `full_text() -> str`;
    - `class PdfReadError(Exception)` egy `code: Literal["corrupt_pdf", "encrypted", "no_text"]` attribútummal; `read_pdf(path: Path) -> PdfText`.
  - A sorazonosító formája `p{oldal}:l{sor}`, 1-től számozva.
  - `extraction/schema.py`:
    - `FieldName` Literal a 10 mezővel (ARCHITECTURE.md 1.);
    - `Field(value: str | date | Decimal, raw: str, page: int, line_id: str, label: str | None, bbox: tuple[float, float, float, float] | None = None)`;
    - `Severity = Literal["fatal", "uncertain", "info"]`; `Issue(code: str, severity: Severity, message: str, field: FieldName | None = None)`;
    - `Extraction(method: Literal["rules", "llm"], fields: dict[FieldName, Field], totals: dict[Literal["net", "vat"], Field], issues: list[Issue], kind: Literal["invoice", "credit_note", "proforma"] = "invoice")`;
    - `InvoiceFields` (a 10 mező tipizált, `None`-t is megengedő értékei); `Extraction.to_fields() -> InvoiceFields`;
    - `extraction_to_json(e: Extraction) -> dict[str, Any]`, `extraction_from_json(d: dict[str, Any]) -> Extraction`;
    - `PROCESSOR_VERSION = "1"`;
    - `ISSUE_CODES: dict[str, tuple[Severity, str]]`: kód → súlyosság és magyar üzenet. Minden későbbi feladat innen veszi a kódot.
  - `tests/pdf_builder.py`: `make_pdf(pages: list[list[tuple[float, float, str]]]) -> PdfText`. A tuple `(x0, top, szöveg)`. Az azonos `top`-ú elemek egy sorba kerülnek, külön szegmensként.
  - `tests/fixtures/specs.py`: `Expected` (az `InvoiceFields` mezői, plusz `direction: Literal["incoming", "outgoing"] | None` és `issue_codes: frozenset[str]`); `FixtureSpec(name: str, pages: list[list[tuple[float, float, str, float]]], expected: Expected | None)`, ahol a tuple `(x, y, szöveg, betűméret)`; `SPECS: list[FixtureSpec]`.

Az `ISSUE_CODES` kezdeti tartalma. A későbbi feladatok bővíthetik, de ezeket a kódokat használják.

| Súlyosság | Kódok |
|---|---|
| `fatal` | `not_pdf`, `too_large`, `corrupt_pdf`, `encrypted`, `no_text`, `not_invoice`, `own_company_missing`, `unsupported_currency` |
| `uncertain` | `missing_field`, `ambiguous_field`, `date_format_ambiguous`, `gross_mismatch`, `due_date_before_issue`, `party_roles_unclear`, `own_company_role_unclear`, `partner_tax_id_missing`, `value_not_in_source` |
| `info` | `huf_line_ignored`, `due_date_computed`, `credit_note` |
| folyamat | `interrupted`, `internal`, `llm_unavailable`, `llm_invalid_response`, `fx_unavailable`, `fx_future_date`, `duplicate_mismatch` |

- [x] **Step 1: A fixtúragenerátor megírása.** A `make_pdfs.py` a `SPECS` alapján reportlabbal rajzol (`Canvas(..., invariant=1)`, hogy a kimenet bájtra determinisztikus legyen), és a `tests/fixtures/pdf/<name>.pdf` fájlba ment. Az elvárt értékeket kézzel írd a `specs.py`-ba, ne a kinyerő kimenetéből. Kitalált cégnevekkel és adószámokkal dolgozz; a mi cégünk adatai a feladatból jönnek.

| Fixtúra | Mit tesztel | Kulcsértékek |
|---|---|---|
| `hu_table` | magyar, HUF, címke balra, érték jobbra; bejövő | `1 234 567 Ft`, `2026.03.15.` |
| `hu_table_resaved` | ugyanaz a számla, más bájtok (más `setTitle`) | mint a `hu_table` |
| `hu_table_other_total` | ugyanaz a számlaszám és kiállító, más bruttó | duplikátum-eltérés |
| `en_letterhead_billto` | angol, USD, kiállító a fejlécben, csak „Bill to” címke, MDY dátum | `March 2, 2026`, `$2,500.00` |
| `de_erp` | német, EUR, címkék egy fejlécsorban, értékek alattuk | `Fällig am`, `1.234,56 €` |
| `fr_facture` | francia, EUR, hónapnév, `Net à payer` | `15 mars 2026`, `1 234,56 €` |
| `es_factura` | spanyol, EUR, `Total a pagar`, DMY dátum, legalább egy döntő dátummal | `25/03/2026` |
| `it_fattura` | olasz, EUR, `Totale da pagare`, `P.IVA` | |
| `pl_faktura` | lengyel, PLN, `Do zapłaty`, `zł` | `15.03.2026` |
| `gb_buyer_first` | angol, GBP, a vevő blokkja van felül; kimenő | szerepkör nem a helyzetből |
| `bilingual_hu_en` | minden címke kétszer (`Számlaszám / Invoice No.`); kimenő, kiállító `HU26481937` | F3 |
| `multipage_total_page2` | 1. oldal: tételek + `Részösszeg` és `Áthozat`; 2. oldal: nettó, ÁFA, fizetendő | Review Focus 4 |
| `huf_vat_line` | EUR-számla `ÁFA forintban` sorral és saját árfolyammal | F4, `huf_line_ignored` |
| `credit_note` | `Jóváíró számla`, `-50 000 Ft` | F7, bruttó `Decimal("-50000")` |
| `proforma` | `Díjbekérő` | F8, `not_invoice` |
| `no_fulfillment` | nincs teljesítési dátum | F5, `missing_field` |
| `payment_terms` | nincs határidő, `Fizetési feltétel: 15 nap` | F6, `due_date_computed` |
| `due_before_issue` | a határidő korábbi a kiállításnál | F11 |
| `conflicting_totals` | két eltérő „Fizetendő”, egyik sem nettó + ÁFA | `ambiguous_field` |
| `not_ours` | egyik fél sem a mi cégünk | F9, `own_company_missing` |
| `no_text` | csak rajzolt téglalap, szöveg nélkül | F2 |
| `encrypted` | felhasználói jelszóval titkosítva | F1 |
| `corrupt` | a `hu_table` bájtjai félbevágva | F1 |
| `not_a_pdf` | szövegfájl `.pdf` kiterjesztéssel | F1 (a feltöltésnél szűrjük) |

- [x] **Step 2: Generálás.** `.venv/bin/python -m tests.fixtures.make_pdfs`. Elvárt: 24 fájl a `tests/fixtures/pdf/` mappában, és egy második futtatás után a `git status` nem mutat változást.
- [x] **Step 3: A hibás tesztek megírása**

```python
FIX = Path(__file__).parent / "fixtures" / "pdf"

def test_reads_all_pages_with_stable_line_ids() -> None:
    pdf = read_pdf(FIX / "multipage_total_page2.pdf")
    assert [p.number for p in pdf.pages] == [1, 2]
    first = next(pdf.lines())
    assert first.id == "p1:l1" and pdf.line("p1:l1") == first
    assert "Fizetendő" in pdf.full_text()

def test_columns_become_separate_segments() -> None:
    pdf = read_pdf(FIX / "gb_buyer_first.pdf")
    assert any(len(line.segments) >= 2 for line in pdf.lines())

@pytest.mark.parametrize("name,code", [
    ("no_text", "no_text"), ("encrypted", "encrypted"), ("corrupt", "corrupt_pdf"), ("not_a_pdf", "corrupt_pdf"),
])
def test_unreadable_pdfs(name: str, code: str) -> None:
    with pytest.raises(PdfReadError) as exc:
        read_pdf(FIX / f"{name}.pdf")
    assert exc.value.code == code

def test_extraction_json_round_trip() -> None:
    e = Extraction("rules", {"gross_amount": Field(Decimal("-12.50"), "-12,50", 1, "p1:l3", "Total")}, {}, [])
    assert extraction_from_json(extraction_to_json(e)) == e
```

- [x] **Step 4: Futtatás.** `.venv/bin/pytest tests/test_pdf_text.py -v`. Elvárt: FAIL.
- [x] **Step 5: Megvalósítás.**
  - A `read_pdf` a `pdfplumber` `page.extract_words()` kimenetéből dolgozik. A szavak egy sorba kerülnek, ha `top` értékük legfeljebb 3 ponttal tér el. Egy soron belül új szegmens kezdődik, ha a rés nagyobb a betűméret 1,5-szeresénél.
  - Titkosított fájlnál a pdfminer jelszóhibája `encrypted` lesz, más megnyitási hiba `corrupt_pdf`. Ha a teljes szöveg szóközök nélkül 20 karakternél rövidebb, `no_text`.
  - Diagnosztikai belépési pont: `python -m app.pdf.text <fájl>` soronként kiírja az azonosítót, az `x0` értéket és a szegmenseket.
- [x] **Step 6: Futtatás.** Elvárt: PASS. `.venv/bin/python -m app.pdf.text ../invoices/<bármelyik>.pdf` olvasható sorokat ír ki.
- [x] **Step 7: Commit-pont.** `feat: read PDF text with line ids and generate test invoices`

---

### 1. szakasz ellenőrzése

- [x] `cd backend && .venv/bin/pytest && .venv/bin/ruff check . && .venv/bin/mypy`. Elvárt: minden zöld, a kimenetet idézd.
- [x] `.venv/bin/python -m app.pdf.text ../invoices/<fájl>.pdf` legalább három különböző nyelvű és egy többoldalas valódi számlára. Elvárt: olvasható sorok, oldalankénti sorazonosítóval, az oszlopok külön szegmensben. Írd le, ha valamelyik számla szövegrétege szokatlan.
- [x] Állj meg, és foglald össze a szakaszt a felhasználónak.

---

## 2. szakasz: Szabályalapú kinyerés, ellenőrzés, irány

Eredmény: egy PDF-ből adatbázis és hálózat nélkül előáll a 10 mező, az ellenőrzés hibalistája, az irány és a partner. Ez a legkockázatosabb rész, ezért kerül előre.

### Task 5: Címkeszótár és értékkeresés

**Files:**
- Create: `backend/app/extraction/labels.py`, `backend/app/extraction/locate.py`, `backend/tests/test_labels.py`

**Interfaces:**
- Consumes: `PdfText`, `Line`, `Segment` (Task 4).
- Produces:
  - `LabelKey = Literal["invoice_number", "issue_date", "fulfillment_date", "due_date", "payable", "gross_total", "net_total", "vat_total", "carried_forward", "seller", "buyer", "tax_id", "payment_terms", "credit_note", "proforma", "fx_conversion"]`; `LABELS: dict[LabelKey, tuple[str, ...]]`.
  - `LabelHit(key: LabelKey, line_id: str, page: int, segment_index: int, end: int, x0: float, x1: float, text: str)`, ahol `end` a címke vége a szegmens szövegében.
  - `find_all_labels(pdf: PdfText) -> list[LabelHit]`; `hits_for(hits: Sequence[LabelHit], key: LabelKey) -> list[LabelHit]`; `normalize_label_text(s: str) -> str`.
  - `Candidate(value: T, raw: str, line_id: str, page: int, label: str, position: Literal["same_line", "below"])`; `values_for_label(pdf: PdfText, hit: LabelHit, parse: Callable[[str], T | None], all_hits: Sequence[LabelHit]) -> list[Candidate[T]]`.

A szótár kiinduló tartalma nyelvenként (magyar, angol, német, francia, spanyol, olasz, lengyel). A valódi számlák alapján a 9. feladatban bővül.

| Kulcs | Példák |
|---|---|
| `invoice_number` | Számlaszám, Számla sorszáma, Invoice No., Invoice number, Invoice #, Rechnungsnummer, Rechnung Nr., N° de facture, Facture n°, Número de factura, Factura nº, Numero fattura, Fattura n., Numer faktury, Faktura nr |
| `issue_date` | Kiállítás dátuma, Számla kelte, Kelt, Invoice date, Date of issue, Issue date, Rechnungsdatum, Ausstellungsdatum, Date de facture, Date d'émission, Fecha de factura, Fecha de emisión, Data fattura, Data di emissione, Data wystawienia |
| `fulfillment_date` | Teljesítés dátuma, Teljesítés kelte, Teljesítés, Delivery date, Date of supply, Service date, Tax point, Leistungsdatum, Lieferdatum, Date de livraison, Date de prestation, Fecha de operación, Fecha de entrega, Data di consegna, Data operazione, Data sprzedaży, Data dostawy, Data wykonania usługi |
| `due_date` | Fizetési határidő, Esedékesség, Due date, Payment due, Fälligkeitsdatum, Fällig am, Zahlbar bis, Date d'échéance, Échéance, Fecha de vencimiento, Vencimiento, Data di scadenza, Scadenza, Termin płatności |
| `payable` | Fizetendő, Fizetendő összeg, Amount due, Total due, Balance due, Zahlbetrag, Zu zahlen, Net à payer, Montant à payer, Total a pagar, Importe a pagar, Totale da pagare, Do zapłaty |
| `gross_total` | Bruttó összesen, Végösszeg, Összesen, Grand total, Total, Gesamtbetrag, Rechnungsbetrag, Total TTC, Total factura, Totale documento, Razem brutto |
| `net_total` | Nettó összesen, Nettó, Subtotal, Net amount, Zwischensumme, Nettobetrag, Total HT, Base imponible, Imponibile, Razem netto |
| `vat_total` | ÁFA, ÁFA összesen, VAT, Tax, MwSt., USt., TVA, IVA, Podatek VAT |
| `carried_forward` | Áthozat, Részösszeg, Carried forward, Subtotal this page, Übertrag, Report, Suma ... , Riporto, Przeniesienie |
| `seller` | Eladó, Szállító, Kiállító, Seller, Supplier, From, Verkäufer, Lieferant, Rechnungssteller, Émetteur, Fournisseur, Vendeur, Emisor, Proveedor, Fornitore, Cedente, Sprzedawca |
| `buyer` | Vevő, Megrendelő, Buyer, Bill to, Customer, Sold to, Käufer, Kunde, Rechnungsempfänger, Client, Acheteur, Destinataire, Cliente, Comprador, Committente, Cessionario, Nabywca |
| `tax_id` | Adószám, Közösségi adószám, Tax ID, VAT No., VAT number, EIN, USt-IdNr., Steuernummer, N° TVA, NIF, CIF, P.IVA, Partita IVA, NIP |
| `payment_terms` | Fizetési feltétel, Payment terms, Zahlungsbedingungen, Conditions de paiement, Condiciones de pago, Termini di pagamento, Warunki płatności |
| `credit_note` | Jóváíró számla, Helyesbítő számla, Sztornó, Credit note, Gutschrift, Avoir, Nota de crédito, Nota di credito, Faktura korygująca |
| `proforma` | Díjbekérő, Proforma, Előlegbekérő, Pro forma invoice, Proformarechnung, Facture pro forma, Factura proforma, Fattura proforma, Faktura pro forma |
| `fx_conversion` | Árfolyam, ÁFA forintban, HUF-ban, Exchange rate, Wechselkurs, Kurs, Taux de change, Tipo de cambio, Tasso di cambio |

- [ ] **Step 1: A hibás tesztek megírása**

```python
def ids(c: list[Candidate[str]]) -> list[str]:
    return [x.raw for x in c]

def test_value_right_of_label() -> None:
    pdf = make_pdf([[(50, 100, "Számlaszám:"), (200, 100, "NW-2026-0001")]])
    hit = hits_for(find_all_labels(pdf), "invoice_number")[0]
    assert ids(values_for_label(pdf, hit, str.strip, find_all_labels(pdf))) == ["NW-2026-0001"]

def test_value_in_same_segment_after_label() -> None:
    pdf = make_pdf([[(50, 100, "Invoice No.: INV-7")]])
    hits = find_all_labels(pdf)
    assert ids(values_for_label(pdf, hits_for(hits, "invoice_number")[0], str.strip, hits)) == ["INV-7"]

def test_value_below_label_in_same_column_only() -> None:
    pdf = make_pdf([
        [(50, 100, "Rechnungsdatum"), (300, 100, "Fällig am")],
        [(50, 115, "01.03.2026"), (300, 115, "31.03.2026")],
    ])
    hits = find_all_labels(pdf)
    due = values_for_label(pdf, hits_for(hits, "due_date")[0], str.strip, hits)
    assert ids(due) == ["31.03.2026"] and due[0].position == "below"

def test_search_stops_at_next_label() -> None:
    pdf = make_pdf([[(50, 100, "Fizetési határidő:")], [(50, 115, "Fizetendő:"), (200, 115, "100 Ft")]])
    hits = find_all_labels(pdf)
    assert values_for_label(pdf, hits_for(hits, "due_date")[0], str.strip, hits) == []

def test_longest_label_wins_across_keys() -> None:
    hits = find_all_labels(make_pdf([[(50, 100, "Net à payer"), (300, 100, "1 234,56 €")]]))
    assert [h.key for h in hits] == ["payable"]

def test_matching_ignores_case_accents_and_punctuation() -> None:
    for text in ["FIZETÉSI HATÁRIDŐ:", "Fizetesi hatarido", "fizetési határidő ."]:
        assert [h.key for h in find_all_labels(make_pdf([[(50, 100, text)]]))] == ["due_date"]

def test_label_must_match_whole_words() -> None:
    assert find_all_labels(make_pdf([[(50, 100, "Totalbetrag Service")]])) == []
```

- [ ] **Step 2: Futtatás.** `.venv/bin/pytest tests/test_labels.py -v`. Elvárt: FAIL.
- [ ] **Step 3: Megvalósítás.**
  - A `normalize_label_text` kisbetűsít, eltávolítja az ékezeteket (NFKD), a végéről a `:`, `#`, `.` karaktereket, és összevonja a szóközöket.
  - A címke csak egész szavakra illeszkedhet. Ha két találat átfed, a hosszabb nyer, kulcstól függetlenül.
  - Keresési sorrend: a szegmens maradéka a címke után, utána a sor jobbra eső szegmensei, végül legfeljebb 3 sor lefelé, ha a sor átfed a címke x-tartományával.
  - A keresés megáll a következő címkénél, és akkor is, ha a függőleges rés nagyobb a sormagasság kétszeresénél.
- [ ] **Step 4: Futtatás.** Elvárt: PASS.
- [ ] **Step 5: Commit-pont.** `feat: add multilingual label dictionary and label-value locator`

---

### Task 6: Kiállító és vevő

**Files:**
- Create: `backend/app/extraction/parties.py`, `backend/tests/test_parties.py`

**Interfaces:**
- Consumes: `find_all_labels`, `LabelHit` (Task 5), `find_tax_ids`, `tax_key` (Task 3), `Field`, `Issue`, `ISSUE_CODES` (Task 4).
- Produces: `extract_parties(pdf: PdfText, hits: Sequence[LabelHit]) -> tuple[dict[FieldName, Field], list[Issue]]`. Az `issuer_name`, `issuer_tax_id`, `buyer_name`, `buyer_tax_id` mezőket tölti ki.

- [ ] **Step 1: A hibás tesztek megírása**

```python
def names(f: dict[FieldName, Field]) -> tuple[object, ...]:
    return tuple(f[k].value if k in f else None for k in
                 ("issuer_name", "issuer_tax_id", "buyer_name", "buyer_tax_id"))

def test_side_by_side_blocks() -> None:
    pdf = make_pdf([
        [(50, 100, "Eladó:"), (300, 100, "Vevő:")],
        [(50, 115, "Alfa Szerviz Kft."), (300, 115, "Nordwind Solutions Kft.")],
        [(50, 130, "Adószám: 12345678-2-41"), (300, 130, "Adószám: 26481937-2-43")],
    ])
    fields, issues = extract_parties(pdf, find_all_labels(pdf))
    assert names(fields) == ("Alfa Szerviz Kft.", "12345678-2-41", "Nordwind Solutions Kft.", "26481937-2-43")
    assert issues == []

def test_buyer_block_above_seller_block() -> None:
    pdf = make_pdf([
        [(50, 100, "Bill to:")], [(50, 115, "Beta Ltd.")], [(50, 130, "VAT: GB123456789")],
        [(300, 300, "Supplier:")], [(300, 315, "Nordwind Solutions Kft.")], [(300, 330, "VAT: HU26481937")],
    ])
    fields, _ = extract_parties(pdf, find_all_labels(pdf))
    assert names(fields) == ("Nordwind Solutions Kft.", "HU26481937", "Beta Ltd.", "GB123456789")

def test_letterhead_issuer_when_only_buyer_label() -> None:
    pdf = make_pdf([
        [(50, 40, "Gamma Cloud Inc.")], [(50, 55, "EIN 12-3456789")],
        [(50, 150, "Bill to")], [(50, 165, "Nordwind Solutions Kft.")], [(50, 180, "Tax ID: 26481937-2-43")],
    ])
    fields, _ = extract_parties(pdf, find_all_labels(pdf))
    assert names(fields) == ("Gamma Cloud Inc.", "12-3456789", "Nordwind Solutions Kft.", "26481937-2-43")

def test_prefers_prefixed_vat_id_in_block() -> None:
    pdf = make_pdf([
        [(50, 100, "Verkäufer")], [(50, 115, "Delta GmbH")],
        [(50, 130, "Steuernummer 12/345/67890")], [(50, 145, "USt-IdNr. DE123456789")],
        [(300, 100, "Kunde")], [(300, 115, "Nordwind Solutions Kft.")], [(300, 130, "HU26481937")],
    ])
    fields, _ = extract_parties(pdf, find_all_labels(pdf))
    assert fields["issuer_tax_id"].value == "DE123456789"

def test_no_role_information() -> None:
    pdf = make_pdf([[(50, 100, "Epsilon Kft.")], [(50, 115, "Nordwind Solutions Kft.")]])
    _, issues = extract_parties(pdf, find_all_labels(pdf))
    assert [i.code for i in issues] == ["party_roles_unclear"]
```

- [ ] **Step 2: Futtatás.** `.venv/bin/pytest tests/test_parties.py -v`. Elvárt: FAIL.
- [ ] **Step 3: Megvalósítás.**
  - **Blokk:** a `seller` vagy `buyer` címke alatti sorok a címke oszlopában. A blokk a következő szerepkör-címkénél, egy nem fél-típusú címkénél (dátum, összeg) vagy egy kétsornyi résnél ér véget.
  - **Név:** a címke utáni szöveg ugyanabban a sorban, vagy a blokk első sora, amely nem cím, nem adószám és nem címke.
  - **Adószám:** a blokkban az első olyan jelölt, amelynek `tax_key` értéke `hu` vagy `eu_vat`; ha ilyen nincs, az első jelölt.
  - **Csak `buyer` címke van:** a kiállító az 1. oldal vevőblokkon kívüli első adószámának blokkja, a név ennek a blokknak az első sora.
  - **Egyik címke sincs:** `party_roles_unclear` (uncertain).
- [ ] **Step 4: Futtatás.** Elvárt: PASS.
- [ ] **Step 5: Commit-pont.** `feat: extract issuer and buyer blocks`

---

### Task 7: Számlaszám és dátumok

**Files:**
- Create: `backend/app/extraction/rules.py` (első rész), `backend/tests/test_rules_dates.py`

**Interfaces:**
- Consumes: `values_for_label` (Task 5), `parse_date`, `detect_date_order`, `find_dates` (Task 2).
- Produces:
  - `parse_invoice_number(raw: str) -> str | None`;
  - `pick_invoice_number(pdf: PdfText, hits: Sequence[LabelHit]) -> tuple[Field | None, list[Issue]]`;
  - `pick_dates(pdf: PdfText, hits: Sequence[LabelHit]) -> tuple[dict[FieldName, Field], list[Issue]]`, amely az `issue_date`, `fulfillment_date` és `due_date` mezőket tölti ki.

- [ ] **Step 1: A hibás tesztek megírása**

```python
@pytest.mark.parametrize("raw,expected", [
    ("NW-2026-0001", "NW-2026-0001"), ("No. DL/2026/00008", "DL/2026/00008"),
    ("# INV-77", "INV-77"), ("n° F2026-0158", "F2026-0158"), ("Original", None),
])
def test_parse_invoice_number(raw: str, expected: str | None) -> None:
    assert parse_invoice_number(raw) == expected

def test_three_dates_from_separate_labels() -> None:
    pdf = make_pdf([[(50, 100, "Kiállítás dátuma: 2026.03.01.")],
                    [(50, 115, "Teljesítés dátuma: 2026.02.28.")],
                    [(50, 130, "Fizetési határidő: 2026.03.16.")]])
    fields, issues = pick_dates(pdf, find_all_labels(pdf))
    assert (fields["issue_date"].value, fields["fulfillment_date"].value, fields["due_date"].value) == (
        date(2026, 3, 1), date(2026, 2, 28), date(2026, 3, 16))
    assert issues == []

def test_document_wide_date_order_resolves_ambiguous_date() -> None:
    pdf = make_pdf([[(50, 100, "Invoice date: 04/03/2026")], [(50, 115, "Due date: 04/25/2026")]])
    fields, _ = pick_dates(pdf, find_all_labels(pdf))
    assert fields["issue_date"].value == date(2026, 4, 3)

def test_unresolvable_date_order_is_uncertain() -> None:
    pdf = make_pdf([[(50, 100, "Invoice date: 04/03/2026")], [(50, 115, "Due date: 05/03/2026")]])
    _, issues = pick_dates(pdf, find_all_labels(pdf))
    assert "date_format_ambiguous" in {i.code for i in issues}

def test_missing_fulfillment_is_not_copied_from_issue_date() -> None:
    pdf = make_pdf([[(50, 100, "Számla kelte: 2026.03.01.")], [(50, 115, "Fizetési határidő: 2026.03.16.")]])
    fields, issues = pick_dates(pdf, find_all_labels(pdf))
    assert "fulfillment_date" not in fields
    assert ("missing_field", "fulfillment_date") in {(i.code, i.field) for i in issues}

def test_due_date_from_payment_terms() -> None:
    pdf = make_pdf([[(50, 100, "Számla kelte: 2026.03.01.")], [(50, 115, "Teljesítés: 2026.03.01.")],
                    [(50, 130, "Fizetési feltétel: 15 nap")]])
    fields, issues = pick_dates(pdf, find_all_labels(pdf))
    assert fields["due_date"].value == date(2026, 3, 16) and fields["due_date"].label == "payment_terms"
    assert "due_date_computed" in {i.code for i in issues}

def test_conflicting_values_for_one_field() -> None:
    pdf = make_pdf([[(50, 100, "Due date: 2026-03-16")], [(50, 300, "Payment due: 2026-03-20")]])
    _, issues = pick_dates(pdf, find_all_labels(pdf))
    assert ("ambiguous_field", "due_date") in {(i.code, i.field) for i in issues}
```

- [ ] **Step 2: Futtatás.** `.venv/bin/pytest tests/test_rules_dates.py -v`. Elvárt: FAIL.
- [ ] **Step 3: Megvalósítás.**
  - A dátumsorrendet a `detect_date_order` adja a dokumentum összes `find_dates` találatából.
  - Mezőnként a jelöltek értéke alapján deduplikálunk. Ha egy mezőre több eltérő érték marad, `ambiguous_field`.
  - A fizetési feltételből (`payment_terms` címke, „N nap / days / Tage / jours / días / giorni / dni”, „Net N”) csak akkor számolunk határidőt, ha van kiállítási dátum és nincs határidő-címke. Ilyenkor a határidő a kiállítás + N nap, mellé `due_date_computed` (info).
  - Hiányzó mezőnél `missing_field` a mező nevével.
- [ ] **Step 4: Futtatás.** Elvárt: PASS.
- [ ] **Step 5: Commit-pont.** `feat: extract invoice number and the three dates`

---

### Task 8: Pénznem, végösszeg, bizonylattípus

**Files:**
- Create: `backend/app/extraction/amounts.py`, `backend/tests/test_amounts.py`

**Interfaces:**
- Consumes: Task 2, Task 5.
- Produces:
  - `detect_kind(hits: Sequence[LabelHit]) -> Literal["invoice", "credit_note", "proforma"]`;
  - `pick_currency(pdf: PdfText, hits: Sequence[LabelHit]) -> Field | None`;
  - `AmountsResult(gross: Field | None, net: Field | None, vat: Field | None, issues: list[Issue])`;
  - `pick_totals(pdf: PdfText, hits: Sequence[LabelHit], currency: str | None, kind: str) -> AmountsResult`.

A bruttó kiválasztása:

```
jelöltek  = values_for_label minden payable és gross_total találatra, parse_amount a dokumentum stílusával
kizárva   = a net_total, vat_total, carried_forward címkéjű sorok és oszlopaik;
            devizás számlán az fx_conversion címkéjű vagy HUF/Ft jelölésű sorok (F4: info huf_line_ignored)
szint     = payable előbb, mint gross_total
a legjobb nem üres szint jelöltjei, érték szerint deduplikálva (F3):
  egy érték            -> ez a bruttó
  több érték           -> amelyik egyenlő nettó + ÁFA-val; ha pontosan egy ilyen van, az, különben ambiguous_field
credit_note és pozitív érték -> negáljuk, info credit_note
```

- [ ] **Step 1: A hibás tesztek megírása**

```python
FIX = Path(__file__).parent / "fixtures" / "pdf"

def totals(name: str) -> AmountsResult:
    pdf = read_pdf(FIX / f"{name}.pdf"); hits = find_all_labels(pdf)
    cur = pick_currency(pdf, hits)
    return pick_totals(pdf, hits, cur.value if cur else None, detect_kind(hits))

def test_payable_beats_net_and_vat() -> None:
    pdf = make_pdf([[(50, 100, "Nettó összesen:"), (300, 100, "1 000,00 EUR")],
                    [(50, 115, "ÁFA 27%:"), (300, 115, "270,00 EUR")],
                    [(50, 130, "Fizetendő:"), (300, 130, "1 270,00 EUR")]])
    r = pick_totals(pdf, find_all_labels(pdf), "EUR", "invoice")
    assert (r.gross.value, r.net.value, r.vat.value) == (Decimal("1270.00"), Decimal("1000.00"), Decimal("270.00"))

def test_gross_on_second_page_ignores_carried_forward() -> None:
    r = totals("multipage_total_page2")
    assert r.gross is not None and r.gross.page == 2 and r.issues == []

def test_bilingual_equal_values_merge() -> None:
    r = totals("bilingual_hu_en")
    assert r.gross is not None and "ambiguous_field" not in {i.code for i in r.issues}

def test_huf_conversion_line_is_ignored_on_eur_invoice() -> None:
    r = totals("huf_vat_line")
    assert r.gross is not None and "huf_line_ignored" in {i.code for i in r.issues}

def test_conflicting_payable_values() -> None:
    assert ("ambiguous_field", "gross_amount") in {(i.code, i.field) for i in totals("conflicting_totals").issues}

def test_credit_note_is_negative() -> None:
    assert totals("credit_note").gross.value == Decimal("-50000")

def test_kind_and_currency() -> None:
    pdf = read_pdf(FIX / "proforma.pdf")
    assert detect_kind(find_all_labels(pdf)) == "proforma"
    pdf = read_pdf(FIX / "pl_faktura.pdf")
    assert pick_currency(pdf, find_all_labels(pdf)).value == "PLN"
```

- [ ] **Step 2: Futtatás.** `.venv/bin/pytest tests/test_amounts.py -v`. Elvárt: FAIL.
- [ ] **Step 3: Megvalósítás** a fenti algoritmus szerint.
  - **Pénznem:** a bruttó- és fizetendő-jelöltek sorában, vagy a hozzájuk tartozó oszlopfejlécben (`Összeg (EUR)`) álló pénznem dönt. Ha ott nincs, a dokumentum összegsoraiban leggyakoribb pénznem, az `fx_conversion` sorok kivételével.
  - **Számstílus:** a `detect_number_style` a dokumentum összes `find_amounts` találatán fut.
- [ ] **Step 4: Futtatás.** Elvárt: PASS.
- [ ] **Step 5: Commit-pont.** `feat: pick currency, gross total and document kind`

---

### Task 9: A szabályalapú kinyerő és a regressziós mérés

**Files:**
- Modify: `backend/app/extraction/rules.py`, `backend/app/extraction/labels.py`
- Create: `backend/tests/test_extraction.py`, `backend/tests/test_regression_local.py`

**Interfaces:**
- Consumes: Task 5–8.
- Produces: `extract_rules(pdf: PdfText) -> Extraction`, `method="rules"`. A `proforma` típus `not_invoice` (fatal) hibát ad.

- [ ] **Step 1: A hibás tesztek megírása**

```python
FIX = Path(__file__).parent / "fixtures" / "pdf"
FIELDS = ("invoice_number", "issuer_name", "issuer_tax_id", "buyer_name", "buyer_tax_id",
          "issue_date", "fulfillment_date", "due_date", "currency", "gross_amount")

@pytest.mark.parametrize("spec", [s for s in SPECS if s.expected], ids=lambda s: s.name)
def test_fixture_extraction(spec: FixtureSpec) -> None:
    e = extract_rules(read_pdf(FIX / f"{spec.name}.pdf"))
    got = e.to_fields()
    diffs = [f"{f}: {getattr(got, f)!r} != {getattr(spec.expected, f)!r}" for f in FIELDS
             if not same(f, getattr(got, f), getattr(spec.expected, f))]
    assert not diffs, "\n".join(diffs)
    assert spec.expected.issue_codes <= {i.code for i in e.issues}
```

A `same` a PLAN.md 6. fejezetének „Hogyan mérjük” része szerint hasonlít: a számlaszámot és az összegeket pontosan, a neveket kis- és nagybetűtől és szóközöktől függetlenül, az adószámokat `tax_key` szerint. A `tests/compare.py`-ba kerül, mert a regressziós teszt is használja.

`test_regression_local.py`: `pytest.mark.skipif(not EXPECTED.exists())` az `expected_invoices.json` hiányában. Az `invoices/<kulcs>` fájlt olvassa, a magyar kulcsokat (`szamlaszam`, `kiallito`, `kiallito_adoszam`, `vevo`, `vevo_adoszam`, `kiallitas`, `teljesites`, `hatarido`, `penznem`, `brutto`) a mezőkre képezi le. A `brutto` értéket `Decimal(str(v))`-ként veszi. Minden eltérést egyetlen üzenetben ír ki, számlánként és mezőnként.

- [ ] **Step 2: Futtatás.** `.venv/bin/pytest tests/test_extraction.py tests/test_regression_local.py -v`. Elvárt: FAIL.
- [ ] **Step 3: `extract_rules` összeállítása.** `find_all_labels` egyszer fut, utána a Task 6–8 függvényei.
- [ ] **Step 4: A fixtúra-tesztek zöldre futtatása.** Elvárt: `test_extraction.py` PASS.
- [ ] **Step 5: Iterálás a valódi számlákon.** Futtasd a `test_regression_local.py`-t. Minden eltérésnél:
  1. Nézd meg a sorokat a `python -m app.pdf.text` paranccsal.
  2. A szótárat vagy az általános szabályt javítsd. Kiállítóhoz, fájlnévhez vagy számlaszámhoz kötött elágazás tilos.
  3. Ha a javítás új elrendezést fed le, adj hozzá egy generált fixtúrát a `specs.py`-ban.
  4. Futtasd újra a teljes tesztcsomagot.

  Elvárt: mind a 16 referencia egyezik. Ami nem sikerül, azt a 21. feladat LLM-tartaléka viszi; ezt a README ismert korlátai közé is írd fel.
- [ ] **Step 6: A teljes 100-as csomag diagnosztikája.** Egy eldobható szkript a scratchpadben, nem a repóban, amely mind a 100 PDF-en lefuttatja az `extract_rules` függvényt. Mezőnként megszámolja a hiányzó értékeket és az `uncertain` hibákat. Elvárt: a kimenet a felhasználónak szól, ő dönt, mely esetekre készüljön még referencia.
- [ ] **Step 7: Commit-pont.** `feat: assemble rule-based extractor and measure against references`

---

### Task 10: A kinyert számla ellenőrzése

**Files:**
- Create: `backend/app/extraction/validate.py`, `backend/tests/test_validate.py`

**Interfaces:**
- Consumes: `Extraction`, `PdfText`, normalizálók.
- Produces: `validate(extraction: Extraction, pdf: PdfText) -> list[Issue]`. A kinyerő saját `issues` listáját nem ismétli, csak az új hibákat adja vissza. Mindkét kinyerő ugyanezt használja.

- [ ] **Step 1: A hibás tesztek megírása**

```python
def ext(**fields: Field) -> Extraction:
    return Extraction("rules", dict(fields), {}, [])

PDF = make_pdf([[(50, 100, "Számlaszám: A-1")], [(50, 115, "Fizetendő: 1 270 Ft")]])

def test_required_fields_missing() -> None:
    codes = {(i.code, i.field) for i in validate(ext(), PDF)}
    assert ("missing_field", "gross_amount") in codes and ("missing_field", "invoice_number") in codes

def test_value_must_be_traceable_to_its_line() -> None:
    bad = ext(gross_amount=Field(Decimal("9999"), "9 999 Ft", 1, "p1:l2", "Fizetendő"))
    assert ("value_not_in_source", "gross_amount") in {(i.code, i.field) for i in validate(bad, PDF)}
    good = ext(gross_amount=Field(Decimal("1270"), "1 270 Ft", 1, "p1:l2", "Fizetendő"))
    assert "value_not_in_source" not in {i.code for i in validate(good, PDF)}

def test_net_plus_vat_must_equal_gross() -> None:
    e = ext(gross_amount=Field(Decimal("1270"), "1 270 Ft", 1, "p1:l2", "Fizetendő"))
    e.totals.update(net=Field(Decimal("1000"), "1000", 1, "p1:l2", None),
                    vat=Field(Decimal("260"), "260", 1, "p1:l2", None))
    assert "gross_mismatch" in {i.code for i in validate(e, PDF)}

def test_due_before_issue_is_uncertain() -> None:
    e = ext(issue_date=Field(date(2026, 3, 10), "x", 1, "p1:l1", None),
            due_date=Field(date(2026, 3, 1), "x", 1, "p1:l1", None))
    issue = next(i for i in validate(e, PDF) if i.code == "due_date_before_issue")
    assert issue.severity == "uncertain"
```

- [ ] **Step 2: Futtatás.** `.venv/bin/pytest tests/test_validate.py -v`. Elvárt: FAIL.
- [ ] **Step 3: Megvalósítás.**
  - **Visszakereshetőség:** a `raw` szerepeljen a `line_id` sor szövegében (whitespace-normalizálva), és ugyanazzal a normalizálóval értelmezve adja a `value`-t.
  - **Számtani ellenőrzés:** `|nettó + ÁFA − bruttó| ≤ 0,01`; a jóváírásnál az abszolút értékekkel számolunk.
  - **Kötelező mezők:** mind a 10.
- [ ] **Step 4: Futtatás.** Elvárt: PASS.
- [ ] **Step 5: Commit-pont.** `feat: validate extracted invoices`

---

### Task 11: Irány, partner, duplikátumkulcs

**Files:**
- Modify: `backend/app/domain/company.py`
- Create: `backend/app/domain/dedup.py`, `backend/tests/test_domain.py`
- Modify: `backend/tests/test_regression_local.py` (az `irany` összevetése is)

**Interfaces:**
- Consumes: `InvoiceFields` (Task 4), `tax_key`, `is_own_*` (Task 3).
- Produces:
  - `Classification(direction: Literal["incoming", "outgoing"], partner_name: str, partner_tax_id: str, partner_key: TaxKey)`;
  - `classify(fields: InvoiceFields, full_text: str) -> Classification | Issue`;
  - `invoice_number_key(raw: str) -> str`; `diff(existing: InvoiceFields, new: InvoiceFields) -> list[str]`.

- [ ] **Step 1: A hibás tesztek megírása**

```python
def inv(issuer=("Alfa Kft.", "12345678-2-41"), buyer=("Nordwind Solutions Kft.", "26481937-2-43"), **kw) -> InvoiceFields:
    return InvoiceFields(invoice_number="A-1", issuer_name=issuer[0], issuer_tax_id=issuer[1],
                         buyer_name=buyer[0], buyer_tax_id=buyer[1], issue_date=None, fulfillment_date=None,
                         due_date=None, currency="HUF", gross_amount=Decimal("100"), **kw)

def test_incoming_when_we_are_buyer() -> None:
    c = classify(inv(), "…26481937-2-43…")
    assert c.direction == "incoming" and c.partner_key.key == "HU12345678" and c.partner_name == "Alfa Kft."

def test_outgoing_with_eu_vat_form() -> None:
    c = classify(inv(issuer=("Nordwind Solutions Kft.", "HU26481937"), buyer=("Beta GmbH", "DE123456789")), "HU26481937")
    assert c.direction == "outgoing" and c.partner_key.key == "DE123456789"

def test_name_fallback_only_when_unambiguous() -> None:
    c = classify(inv(buyer=("NORDWIND SOLUTIONS KFT.", None)), "NORDWIND SOLUTIONS KFT.")
    assert isinstance(c, Classification) and c.direction == "incoming"

def test_we_on_both_sides() -> None:
    r = classify(inv(issuer=("Nordwind Solutions Kft.", "26481937-2-43")), "26481937-2-43")
    assert isinstance(r, Issue) and r.code == "own_company_role_unclear" and r.severity == "uncertain"

def test_we_nowhere_in_text() -> None:
    r = classify(inv(buyer=("Gamma Kft.", "87654321-2-42")), "Alfa Kft. Gamma Kft.")
    assert isinstance(r, Issue) and r.code == "own_company_missing" and r.severity == "fatal"

def test_partner_without_tax_id() -> None:
    r = classify(inv(issuer=("Alfa Kft.", None)), "26481937-2-43")
    assert isinstance(r, Issue) and r.code == "partner_tax_id_missing"

def test_dedup_key_and_diff() -> None:
    assert invoice_number_key(" nw-2026 / 0001 ") == "NW-2026/0001"
    assert diff(inv(), inv()) == []
    changed = replace(inv(), gross_amount=Decimal("101"), due_date=date(2026, 1, 1))
    assert diff(inv(), changed) == ["due_date", "gross_amount"]
```

- [ ] **Step 2: Futtatás.** `.venv/bin/pytest tests/test_domain.py -v`. Elvárt: FAIL.
- [ ] **Step 3: Megvalósítás.**
  - Döntési sorrend: adószám alapján; ha a mi oldalunkon nincs adószám, az `is_own_name` dönt.
  - Ha a mi cégünk egyik oldalon sem azonosítható, de az `own_company_mentioned` igaz, `own_company_role_unclear`. Ha a szövegben sincs, `own_company_missing`.
  - A `diff` a `gross_amount`, `currency`, `issue_date`, `fulfillment_date`, `due_date` és `buyer_tax_id` (kulcs szerint) mezőket nézi, ábécérendben adja vissza őket.
- [ ] **Step 4: A regressziós teszt kiegészítése** az `irany` (`bejovo` → `incoming`, `kimeno` → `outgoing`) összevetésével. Futtatás: elvárt PASS.
- [ ] **Step 5: Commit-pont.** `feat: classify direction and partner, add duplicate key`

---

### 2. szakasz ellenőrzése

- [ ] A teljes `pytest`, `ruff` és `mypy` zöld.
- [ ] `.venv/bin/pytest tests/test_regression_local.py -v`. Elvárt: a 16 referencia mezőnként és irányban egyezik. Ha nem, a megmaradt eltéréseket számlánként és mezőnként sorold fel.
- [ ] A Task 9 6. lépésének diagnosztikája a 100 számlán. Elvárt: mezőnként a hiányzó értékek és az `uncertain` hibák száma, a legproblémásabb fájlok listájával.
- [ ] Állj meg, és foglald össze a szakaszt a felhasználónak.

---

## 3. szakasz: MNB-árfolyam és aggregálás

Eredmény: az MNB-kliens, az árfolyam-kiválasztás, a forintra váltás és a kimutatás számításai, tiszta függvényként, adatbázis nélkül.

### Task 12: MNB-kliens

**Files:**
- Create: `backend/app/fx/{__init__,mnb_client}.py`, `backend/app/fx/rates.py` (csak a `Rate` és a `DateRange`), `backend/tests/fixtures/mnb/{rates_2026_03.xml,rates_jpy_unit100.xml,fault.xml}`, `backend/tests/test_mnb_client.py`

**Interfaces:**
- Produces:
  - `fx/rates.py`: `Rate(currency: str, day: date, rate: Decimal, unit: int)`; `DateRange(start: date, end: date)` (zárt intervallum).
  - `fx/mnb_client.py`: `class MnbError(Exception)`; `MnbApi` Protocol a `get_rates(currency: str, start: date, end: date) -> list[Rate]`, `get_currencies() -> set[str]` és `get_date_interval() -> DateRange` metódusokkal; `MnbClient(url: str, timeout_s: float, transport: httpx.BaseTransport | None = None, retries: int = 2)` megvalósítja.

- [ ] **Step 1: Valódi válasz rögzítése.** Futtasd a FELADAT.md 4. pontjának `curl` példáját `2026-03-01` és `2026-03-31` közötti időszakkal, és mentsd el a `rates_2026_03.xml` fájlba. (Az MNB nyilvános szolgáltatás, a fejlesztéshez szabadon hívható.) A `rates_jpy_unit100.xml` kézzel írt: egy nap, `<Rate unit="100" curr="JPY">245,12</Rate>`. A `fault.xml` egy `soap:Fault` válasz.
- [ ] **Step 2: A hibás tesztek megírása**

```python
def client(handler: Callable[[httpx.Request], httpx.Response]) -> MnbClient:
    return MnbClient("http://www.mnb.hu/arfolyamok.asmx", 5, httpx.MockTransport(handler), retries=2)

def fixture(name: str) -> bytes:
    return (Path(__file__).parent / "fixtures" / "mnb" / name).read_bytes()

def test_request_shape_and_parsing() -> None:
    seen: list[httpx.Request] = []
    def h(req: httpx.Request) -> httpx.Response:
        seen.append(req); return httpx.Response(200, content=fixture("rates_2026_03.xml"))
    rates = client(h).get_rates("EUR", date(2026, 3, 1), date(2026, 3, 31))
    req = seen[0]
    assert req.method == "POST" and req.url.scheme == "http"
    assert req.headers["SOAPAction"] == '"http://www.mnb.hu/webservices/MNBArfolyamServiceSoap/GetExchangeRates"'
    assert b"<web:startDate>2026-03-01</web:startDate>" in req.content and b"<web:currencyNames>EUR</web:currencyNames>" in req.content
    assert rates and all(r.currency == "EUR" and r.unit == 1 and isinstance(r.rate, Decimal) for r in rates)
    assert all(r.day.weekday() < 5 for r in rates)

def test_unit_is_read_not_assumed() -> None:
    [r] = client(lambda _: httpx.Response(200, content=fixture("rates_jpy_unit100.xml"))).get_rates("JPY", date(2026, 3, 2), date(2026, 3, 2))
    assert (r.unit, r.rate) == (100, Decimal("245.12"))

def test_soap_fault_raises() -> None:
    with pytest.raises(MnbError):
        client(lambda _: httpx.Response(500, content=fixture("fault.xml"))).get_rates("EUR", date(2026, 3, 1), date(2026, 3, 2))

def test_network_error_retried_then_raises() -> None:
    calls = 0
    def h(req: httpx.Request) -> httpx.Response:
        nonlocal calls; calls += 1; raise httpx.ConnectError("down")
    with pytest.raises(MnbError):
        client(h).get_rates("EUR", date(2026, 3, 1), date(2026, 3, 2))
    assert calls == 3
```

- [ ] **Step 3: Futtatás.** `.venv/bin/pytest tests/test_mnb_client.py -v`. Elvárt: FAIL.
- [ ] **Step 4: Megvalósítás.**
  - A kérés kézzel írt SOAP-boríték, a FELADAT.md példája szerint.
  - A válaszból kivesszük a `GetExchangeRatesResult` szövegét, ezt második `ElementTree.fromstring` hívással dolgozzuk fel. A tizedesvesszőt pontra cseréljük, és `Decimal`-t képzünk.
  - Ha a `unit` attribútum hiányzik, egy `GetCurrencyUnits` hívás pótolja.
  - A `get_currencies` a `GetCurrencies`, a `get_date_interval` a `GetDateInterval` művelettel dolgozik.
  - Hálózati hibánál, `5xx`-nél és feldolgozhatatlan XML-nél `retries` újrapróbálás után `MnbError`.
- [ ] **Step 5: Futtatás.** Elvárt: PASS.
- [ ] **Step 6: Commit-pont.** `feat: add MNB exchange rate SOAP client`

---

### Task 13: Árfolyam-kiválasztás, lefedettség, kerekítés

**Files:**
- Modify: `backend/app/fx/rates.py`
- Create: `backend/tests/test_rates.py`

**Interfaces:**
- Produces:
  - `merge_ranges(ranges: Iterable[DateRange]) -> list[DateRange]`: összevonja az átfedő és szomszédos intervallumokat;
  - `missing_ranges(needed: DateRange, covered: Sequence[DateRange]) -> list[DateRange]`;
  - `select_rate(target: date, rates: Mapping[date, Rate], covered: Sequence[DateRange]) -> Rate | None`;
  - `to_huf(amount: Decimal, rate: Decimal, unit: int) -> int`;
  - `coverage_end(today: date, has_today_quote: bool) -> date`.

- [ ] **Step 1: A hibás tesztek megírása**

```python
D = date
def R(day: date, rate: str, unit: int = 1) -> Rate:
    return Rate("EUR", day, Decimal(rate), unit)

FRI, SAT, SUN, MON = D(2026, 3, 13), D(2026, 3, 14), D(2026, 3, 15), D(2026, 3, 16)
RATES = {FRI: R(FRI, "390.10"), MON: R(MON, "391.00")}
COVERED = [DateRange(D(2026, 3, 1), D(2026, 3, 20))]

def test_quote_on_the_day() -> None:
    assert select_rate(MON, RATES, COVERED) == RATES[MON]

def test_weekend_uses_previous_quote() -> None:
    assert select_rate(SAT, RATES, COVERED) == RATES[FRI]
    assert select_rate(SUN, RATES, COVERED) == RATES[FRI]

def test_holiday_uses_previous_quote() -> None:
    rates = {D(2025, 12, 31): R(D(2025, 12, 31), "385.00")}
    assert select_rate(D(2026, 1, 1), rates, [DateRange(D(2025, 12, 20), D(2026, 1, 1))]).day == D(2025, 12, 31)

def test_uncovered_gap_gives_none() -> None:
    assert select_rate(SAT, RATES, [DateRange(D(2026, 3, 1), FRI)]) is None

def test_missing_and_merge() -> None:
    covered = merge_ranges([DateRange(D(2026, 3, 1), D(2026, 3, 5)), DateRange(D(2026, 3, 6), D(2026, 3, 10))])
    assert covered == [DateRange(D(2026, 3, 1), D(2026, 3, 10))]
    assert missing_ranges(DateRange(D(2026, 2, 25), D(2026, 3, 12)), covered) == [
        DateRange(D(2026, 2, 25), D(2026, 2, 28)), DateRange(D(2026, 3, 11), D(2026, 3, 12))]
    assert missing_ranges(DateRange(D(2026, 3, 2), D(2026, 3, 4)), covered) == []

@pytest.mark.parametrize("amount,rate,unit,expected", [
    ("100.00", "390.105", 1, 39011),
    ("1.00", "390.50", 1, 391),
    ("1.00", "390.49", 1, 390),
    ("1000", "245.12", 100, 2451),
    ("-1.00", "390.50", 1, -391),
])
def test_to_huf_rounds_half_up_per_invoice(amount: str, rate: str, unit: int, expected: int) -> None:
    assert to_huf(Decimal(amount), Decimal(rate), unit) == expected

def test_coverage_end() -> None:
    assert coverage_end(MON, has_today_quote=False) == SUN
    assert coverage_end(MON, has_today_quote=True) == MON
```

- [ ] **Step 2: Futtatás.** `.venv/bin/pytest tests/test_rates.py -v`. Elvárt: FAIL.
- [ ] **Step 3: Megvalósítás.** `to_huf`: `(amount * rate / unit).quantize(Decimal("1"), rounding=ROUND_HALF_UP)`. A negatív összeg a nullától távolodva kerekedik, ami a `ROUND_HALF_UP` viselkedése. A `select_rate` a célnaptól visszafelé keresi az első jegyzést; ha közben egy le nem fedett napba ütközik, `None`.
- [ ] **Step 4: Futtatás.** Elvárt: PASS.
- [ ] **Step 5: Commit-pont.** `feat: select MNB rate by fulfillment date and convert to HUF`

---

### Task 14: Aggregálás

**Files:**
- Create: `backend/app/report/{__init__,aggregate}.py`, `backend/tests/test_aggregate.py`

**Interfaces:**
- Produces:
  - `ReportRow(due_date: date, direction: Literal["incoming", "outgoing"], partner_id: int, partner_name: str, gross_huf: int)`;
  - `MonthPoint(month: str, incoming: int, outgoing: int)`; `PartnerTotal(id: int, name: str, name_variants: list[str], incoming: int, outgoing: int)`;
  - `monthly_series(rows: Sequence[ReportRow]) -> list[MonthPoint]`; `partner_totals(rows: Sequence[ReportRow]) -> list[PartnerTotal]`.

- [ ] **Step 1: A hibás tesztek megírása**

```python
def row(due: str, direction: str, pid: int, name: str, huf: int) -> ReportRow:
    return ReportRow(date.fromisoformat(due), direction, pid, name, huf)

ROWS = [
    row("2026-01-20", "incoming", 1, "Alfa Kft.", 100_000),
    row("2026-01-31", "outgoing", 2, "Beta GmbH", 50_000),
    row("2026-04-02", "incoming", 1, "ALFA KFT.", 25_000),
    row("2026-04-15", "incoming", 1, "Alfa Kft.", 5_000),
]

def test_monthly_series_is_continuous_with_zero_months() -> None:
    assert monthly_series(ROWS) == [
        MonthPoint("2026-01", 100_000, 50_000), MonthPoint("2026-02", 0, 0),
        MonthPoint("2026-03", 0, 0), MonthPoint("2026-04", 30_000, 0)]

def test_series_crosses_year_boundary() -> None:
    s = monthly_series([row("2025-12-01", "incoming", 1, "A", 1), row("2026-01-01", "incoming", 1, "A", 1)])
    assert [p.month for p in s] == ["2025-12", "2026-01"]

def test_empty_input() -> None:
    assert monthly_series([]) == [] and partner_totals([]) == []

def test_partner_totals_merge_by_id_with_zero_missing_direction() -> None:
    assert partner_totals(ROWS) == [
        PartnerTotal(1, "Alfa Kft.", ["ALFA KFT.", "Alfa Kft."], 130_000, 0),
        PartnerTotal(2, "Beta GmbH", ["Beta GmbH"], 0, 50_000)]

def test_name_tie_is_deterministic() -> None:
    rows = [row("2026-01-01", "incoming", 1, "b Kft", 1), row("2026-01-02", "incoming", 1, "B Kft", 1)]
    assert partner_totals(rows)[0].name == "B Kft"

def test_negative_credit_note_reduces_total() -> None:
    assert monthly_series([row("2026-01-01", "incoming", 1, "A", 100), row("2026-01-05", "incoming", 1, "A", -40)])[0].incoming == 60
```

- [ ] **Step 2: Futtatás.** `.venv/bin/pytest tests/test_aggregate.py -v`. Elvárt: FAIL.
- [ ] **Step 3: Megvalósítás.**
  - **Megjelenített név:** a leggyakoribb névváltozat, holtversenynél a kódpont szerint legkisebb.
  - **Névváltozatok:** rendezett lista.
  - **Partnerek sorrendje:** `incoming + outgoing` csökkenő, holtversenynél név szerint.
- [ ] **Step 4: Futtatás.** Elvárt: PASS.
- [ ] **Step 5: Commit-pont.** `feat: aggregate monthly series and partner totals`

---

### 3. szakasz ellenőrzése

- [ ] A teljes `pytest`, `ruff` és `mypy` zöld.
- [ ] Egy scratchpadben futó, eldobható szkript (nem a repóban) a 16 referenciaszámlára:
  - kinyeri a mezőket az `extract_rules` függvénnyel;
  - devizánként egy `MnbClient.get_rates` hívással lekéri az árfolyamokat a valódi MNB-től;
  - kiválasztja az árfolyamot a `select_rate`, átváltja a `to_huf` függvénnyel;
  - összeveti az eredményt a referencia `arfolyam` és `huf` mezőjével.

  Elvárt: mind egyezik, a szombati teljesítéseknél a pénteki árfolyammal.
- [ ] Ugyanez a szkript kiírja a 16 számla `monthly_series` és `partner_totals` eredményét. Elvárt: folyamatos hónapsor, a mi cégünk nem partner.
- [ ] Állj meg, és foglald össze a szakaszt a felhasználónak.

---

## 4. szakasz: Tartós feldolgozás és API

Eredmény: a feltöltéstől a kimutatásig minden működik a felület nélkül. Adatbázis, háttérfeldolgozás, FX-szakasz, REST API.

### Task 15: Adatbázis és fájltár

**Files:**
- Create: `backend/app/db/{__init__,models,session,repositories}.py`, `backend/app/storage.py`, `backend/tests/test_db.py`, `backend/tests/test_storage.py`, `backend/tests/conftest.py`

**Interfaces:**
- Consumes: `TaxKey`, `Rate`, `DateRange`, `ReportRow`, `InvoiceFields`.
- Produces:
  - `models.py`: `Document`, `Invoice`, `Partner`, `ExchangeRate`, `RateCoverage`, `LlmResult`, pontosan az ARCHITECTURE.md 3. fejezetének mezőivel, kulcsaival és indexeivel. A `DocumentStatus` Literal a 7 állapottal.
  - `session.py`: `make_engine(db_path: Path) -> Engine` (`check_same_thread=False`, minden kapcsolaton `PRAGMA journal_mode=WAL`, `busy_timeout=5000`, `foreign_keys=ON`); `init_db(engine: Engine) -> None`; `make_session_factory(engine: Engine) -> sessionmaker[Session]`.
  - `repositories.py`:
    - `register_upload(s, sha256: str, filename: str, size: int, batch_id: str) -> tuple[Document, Literal["accepted", "requeued", "already_uploaded"]]`
    - `claim_queued(s, limit: int) -> list[int]`
    - `get_document(s, doc_id: int) -> Document | None`, `list_documents(s) -> list[Document]`
    - `get_or_create_partner(s, key: TaxKey) -> Partner`
    - `NewInvoice` dataclass (az `invoices` oszlopai az `id` és az `fx_*` mezők nélkül)
    - `insert_invoice(s, data: NewInvoice) -> Invoice`, ütközéskor `DuplicateInvoiceError(existing: Invoice)`, mentési ponttal (`begin_nested`)
    - `waiting_fx_invoices(s) -> list[Invoice]`
    - `load_rates(s, currency: str, start: date, end: date) -> dict[date, Rate]`, `save_rates(s, rates: Sequence[Rate]) -> None`
    - `load_coverage(s, currency: str) -> list[DateRange]`, `add_coverage(s, currency: str, r: DateRange) -> None` (összevonással)
    - `llm_cache_get(s, sha256: str, model: str, schema_version: str) -> dict[str, Any] | None`, `llm_cache_put(...)`
    - `report_rows(s) -> list[ReportRow]`, `excluded_counts(s) -> dict[str, int]`
    - `mark_interrupted(s) -> int`
    - `delete_document(s, doc_id: int) -> list[str]`, `delete_all(s) -> list[str]`: a törlendő fájlok sha256-jai.
  - `storage.py`:
    - `StagedFile(sha256: str, tmp_path: Path, size: int)`; `UploadRejected(code: Literal["not_pdf", "too_large"])`;
    - `stage_upload(src: BinaryIO, tmp_dir: Path, max_bytes: int) -> StagedFile`: darabonként másol és közben hash-el; az első 5 bájt `%PDF-`;
    - `commit_file(staged: StagedFile, files_dir: Path) -> Path` (`os.replace`); `pdf_path(files_dir: Path, sha256: str) -> Path`; `remove_file(files_dir: Path, sha256: str) -> None`.
  - `conftest.py`: `session_factory` fixture (ideiglenes SQLite-fájl, `init_db`).

- [ ] **Step 1: A hibás tesztek megírása**

```python
def test_wal_mode(session_factory) -> None:
    with session_factory() as s:
        assert s.execute(text("PRAGMA journal_mode")).scalar() == "wal"

def test_register_upload_outcomes(session_factory) -> None:
    with session_factory.begin() as s:
        d, o1 = register_upload(s, "a" * 64, "x.pdf", 10, "b1")
        _, o2 = register_upload(s, "a" * 64, "y.pdf", 10, "b2")
        d.status, d.retryable = "error", True
        _, o3 = register_upload(s, "a" * 64, "z.pdf", 10, "b3")
    assert (o1, o2, o3) == ("accepted", "already_uploaded", "requeued")

def test_claim_queued_is_exclusive(session_factory) -> None:
    with session_factory.begin() as s:
        for i in range(5):
            register_upload(s, f"{i:064d}", f"{i}.pdf", 1, "b")
    with session_factory.begin() as s1:
        first = claim_queued(s1, 3)
    with session_factory.begin() as s2:
        second = claim_queued(s2, 3)
    assert len(first) == 3 and len(second) == 2 and not set(first) & set(second)

def test_duplicate_invoice_raises_with_existing(session_factory, new_invoice) -> None:
    with session_factory.begin() as s:
        a = insert_invoice(s, new_invoice)
        with pytest.raises(DuplicateInvoiceError) as exc:
            insert_invoice(s, replace(new_invoice, invoice_number=" " + new_invoice.invoice_number))
        assert exc.value.existing.id == a.id

def test_coverage_merges(session_factory) -> None:
    with session_factory.begin() as s:
        add_coverage(s, "EUR", DateRange(date(2026, 3, 1), date(2026, 3, 5)))
        add_coverage(s, "EUR", DateRange(date(2026, 3, 6), date(2026, 3, 9)))
        assert load_coverage(s, "EUR") == [DateRange(date(2026, 3, 1), date(2026, 3, 9))]

def test_mark_interrupted(session_factory) -> None: ...      # processing -> error, interrupted, retryable
def test_delete_original_removes_invoice_duplicates_and_orphan_partner(session_factory) -> None: ...
```

A `new_invoice` fixture egy kitöltött `NewInvoice` a `conftest.py`-ban. A két utolsó teszt törzsét az állítások alapján írd meg.

`test_storage.py`: helyes sha256 és méret; `UploadRejected("not_pdf")` szöveges tartalomra; `UploadRejected("too_large")` a `max_bytes`-nál nagyobb fájlra; a `commit_file` után az ideiglenes fájl eltűnik, a cél létezik.

- [ ] **Step 2: Futtatás.** `.venv/bin/pytest tests/test_db.py tests/test_storage.py -v`. Elvárt: FAIL.
- [ ] **Step 3: Megvalósítás** az ARCHITECTURE.md 3. fejezete szerint.
  - Pénz `TEXT` (`Decimal` ↔ `str` saját `TypeDecorator`-ral), dátum ISO `TEXT`, JSON oszlop `sqlalchemy.JSON`.
  - A `claim_queued` egyenkénti `UPDATE ... WHERE id=? AND status='queued'` és a `rowcount` ellenőrzése.
  - Az `insert_invoice` az `invoice_number_key` és a partner `tax_key` alapján tölti ki a kulcsmezőket.
- [ ] **Step 4: Futtatás.** Elvárt: PASS.
- [ ] **Step 5: Commit-pont.** `feat: add SQLite schema, repositories and file storage`

---

### Task 16: Egy dokumentum feldolgozása

**Files:**
- Create: `backend/app/processing/{__init__,pipeline}.py`, `backend/tests/test_pipeline.py`

**Interfaces:**
- Consumes: Task 4–11, 15.
- Produces:
  - `LlmUnavailable(Exception)`, `LlmInvalidResponse(Exception)`;
  - `LlmExtractor = Callable[[PdfText, str], Extraction]`: a második paraméter a sha256, a függvény hibánál a fenti két kivételt dobja;
  - `PipelineDeps(session_factory: sessionmaker[Session], files_dir: Path, llm: LlmExtractor | None)`;
  - `process_document(doc_id: int, deps: PipelineDeps) -> None`.

Döntés (ARCHITECTURE.md 1. és 4. fejezet):

```
read_pdf hiba                      -> error, retryable=False, kód a PdfReadError-ból
rules = extract_rules; issues += validate; besorolás = classify
fatal hiba                         -> error, retryable=False (LLM nem fut)
uncertain és deps.llm megvan       -> llm = deps.llm(pdf, sha); ugyanaz az ellenőrzés és besorolás
    LlmUnavailable / LlmInvalidResponse -> error, retryable=True, llm_unavailable / llm_invalid_response, extraction = rules
    a végső eredmény a kevesebb uncertain hibájú; a másik az extraction["alternate"] kulcsba kerül
még mindig uncertain               -> review
egyébként                          -> partner + invoice beszúrása, waiting_fx; DuplicateInvoiceError -> duplicate,
                                      invoice_id = existing.id, issues += duplicate_mismatch(field) a diff alapján
váratlan kivétel                   -> error, retryable=True, internal (stack trace a naplóba)
```

- [ ] **Step 1: A hibás tesztek megírása.** Segédfüggvény: `enqueue(deps, fixture_name) -> int` a fixtúra-PDF-et a `files_dir`-be másolja a sha256-ja szerint, és `register_upload` hívással felveszi.

```python
def status(deps: PipelineDeps, doc_id: int) -> tuple[str, list[str]]:
    with deps.session_factory() as s:
        d = get_document(s, doc_id); return d.status, [i["code"] for i in d.issues]

def test_good_invoice_waits_for_fx(deps) -> None:
    d = enqueue(deps, "hu_table"); process_document(d, deps)
    assert status(deps, d) == ("waiting_fx", [])

@pytest.mark.parametrize("name,code", [("proforma", "not_invoice"), ("no_text", "no_text"),
                                       ("encrypted", "encrypted"), ("not_ours", "own_company_missing")])
def test_fatal_errors_are_not_retryable(deps, name: str, code: str) -> None:
    d = enqueue(deps, name); process_document(d, deps)
    assert status(deps, d) == ("error", [code])

def test_uncertain_without_llm_goes_to_review(deps) -> None:
    d = enqueue(deps, "conflicting_totals"); process_document(d, deps)
    assert status(deps, d)[0] == "review"

def test_llm_fallback_used_when_uncertain(deps_with_llm) -> None: ...   # a hamis LLM jó Extraction-t ad -> waiting_fx, method "llm"
def test_llm_unavailable_is_retryable_and_keeps_rules(deps_with_failing_llm) -> None: ...

def test_same_invoice_other_file_is_duplicate_with_mismatch(deps) -> None:
    a, b, c = (enqueue(deps, n) for n in ("hu_table", "hu_table_resaved", "hu_table_other_total"))
    for d in (a, b, c): process_document(d, deps)
    assert status(deps, b) == ("duplicate", [])
    assert status(deps, c) == ("duplicate", ["duplicate_mismatch"])

def test_same_invoice_two_files_concurrently(deps) -> None:
    a, b = enqueue(deps, "hu_table"), enqueue(deps, "hu_table_resaved")
    with ThreadPoolExecutor(2) as ex:
        list(ex.map(lambda d: process_document(d, deps), [a, b]))
    assert sorted(status(deps, d)[0] for d in (a, b)) == ["duplicate", "waiting_fx"]
```

- [ ] **Step 2: Futtatás.** `.venv/bin/pytest tests/test_pipeline.py -v`. Elvárt: FAIL.
- [ ] **Step 3: Megvalósítás** a döntési táblázat szerint. A dokumentum `issues` mezője `error` esetén csak a fatális vagy folyamathibát tartalmazza, `review` esetén az összes `uncertain` hibát. Az `info` bejegyzések az `extraction` JSON-ban maradnak. Az `extraction` mezőbe kerülő JSON alakja: `{"final": ..., "alternate": ...}`. A `processor_version` a `PROCESSOR_VERSION` értékét kapja.
- [ ] **Step 4: Futtatás.** Elvárt: PASS. A párhuzamos teszt tízszer egymás után is: `for i in $(seq 10); do .venv/bin/pytest tests/test_pipeline.py -k concurrently -q || break; done`.
- [ ] **Step 5: Commit-pont.** `feat: process a document from PDF to accepted invoice`

---

### Task 17: FX-szakasz

**Files:**
- Create: `backend/app/processing/fx_stage.py`, `backend/tests/test_fx_stage.py`

**Interfaces:**
- Consumes: `MnbApi`, `MnbError` (Task 12), Task 13, repositories (Task 15).
- Produces: `run_fx_stage(session_factory: sessionmaker[Session], mnb: MnbApi, today: date) -> None`. A modul egy folyamaton belüli cache-ben tartja a `get_currencies` eredményét.

Lépései: ARCHITECTURE.md 4. fejezet, „Árfolyam (FX-szakasz)”. Az ott nem rögzített részletek:
- Ha egy számlánál a `select_rate` `None`, és a lefedettség kezdete után sincs jegyzés, a visszatekintést duplázzuk (10, 20, 40 … nap), legfeljebb a `get_date_interval().start` napig.
- MNB-hibánál minden érintett számla `waiting_fx` marad, a dokumentum `issues` mezőjébe `fx_unavailable` kerül. Sikeres feldolgozás után ezt töröljük.

- [ ] **Step 1: A hibás tesztek megírása.** A `FakeMnb` naplózza a `get_rates` hívásokat, és egy szótárból válaszol. A `fail_times` paraméterével az első N hívás `MnbError`.

```python
def test_huf_completes_without_calls(env) -> None:
    doc = env.waiting("HUF", fulfillment=date(2026, 3, 14), gross="1000")
    run_fx_stage(env.sf, env.mnb, today=date(2026, 4, 1))
    assert env.state(doc) == ("completed", Decimal("1"), 1, date(2026, 3, 14), 1000) and env.mnb.calls == []

def test_saturday_uses_friday_and_one_call_per_currency(env) -> None:
    a = env.waiting("EUR", fulfillment=date(2026, 3, 14), gross="100.00")   # szombat
    b = env.waiting("EUR", fulfillment=date(2026, 3, 16), gross="10.00")
    env.mnb.quotes("EUR", {date(2026, 3, 13): "390.10", date(2026, 3, 16): "391.00"})
    run_fx_stage(env.sf, env.mnb, today=date(2026, 4, 1))
    assert env.state(a) == ("completed", Decimal("390.10"), 1, date(2026, 3, 13), 39010)
    assert env.state(b)[4] == 3910
    assert len(env.mnb.calls) == 1

def test_second_run_does_not_refetch(env) -> None: ...        # új számla ugyanarra a napra -> 0 új hívás

def test_mnb_outage_then_recovery(env) -> None:
    doc = env.waiting("EUR", fulfillment=date(2026, 3, 16), gross="10.00")
    env.mnb.quotes("EUR", {date(2026, 3, 16): "391.00"}); env.mnb.fail_times = 1
    run_fx_stage(env.sf, env.mnb, today=date(2026, 4, 1))
    assert env.status(doc) == ("waiting_fx", ["fx_unavailable"]) and env.coverage("EUR") == []
    run_fx_stage(env.sf, env.mnb, today=date(2026, 4, 1))
    assert env.status(doc) == ("completed", [])
    run_fx_stage(env.sf, env.mnb, today=date(2026, 4, 1))
    assert len([c for c in env.mnb.calls if c.ok]) == 1

def test_future_fulfillment_waits(env) -> None:
    doc = env.waiting("EUR", fulfillment=date(2026, 5, 1), gross="1")
    run_fx_stage(env.sf, env.mnb, today=date(2026, 4, 1))
    assert env.status(doc) == ("waiting_fx", ["fx_future_date"])

def test_unsupported_currency_is_error_and_invoice_removed(env) -> None: ...   # "XAU" nincs a get_currencies-ben
def test_lookback_doubles_when_no_quote_in_ten_days(env) -> None: ...         # a hívások start dátuma 10, majd 20 nappal korábbi
```

- [ ] **Step 2: Futtatás.** `.venv/bin/pytest tests/test_fx_stage.py -v`. Elvárt: FAIL.
- [ ] **Step 3: Megvalósítás** a fentiek szerint. A szükséges intervallum vége legfeljebb a `coverage_end(today, ...)`. A mai vagy jövőbeli teljesítés `fx_future_date`, amíg nincs mai jegyzés.
- [ ] **Step 4: Futtatás.** Elvárt: PASS.
- [ ] **Step 5: Commit-pont.** `feat: convert waiting invoices to HUF in a batched FX stage`

---

### Task 18: Háttérfeldolgozó és indulás

**Files:**
- Create: `backend/app/processing/queue.py`, `backend/tests/test_worker.py`
- Modify: `backend/app/main.py`

**Interfaces:**
- Consumes: `process_document`, `run_fx_stage`, `claim_queued`, `mark_interrupted`.
- Produces:
  - `Worker(deps: PipelineDeps, mnb: MnbApi, concurrency: int, poll_interval_s: float = 5.0, today: Callable[[], date] = date.today)`, metódusai: `start() -> None`, `stop() -> None`, `wake() -> None` és `run_once() -> None`. A `run_once` szinkron: feldolgozza az összes `queued` tételt, utána egy FX-szakaszt futtat.
  - `recover_on_startup(session_factory) -> None`.
  - `create_app(settings: Settings, *, mnb: MnbApi | None = None, llm: LlmExtractor | None = None, start_worker: bool = True) -> FastAPI`. A lifespan létrehozza az engine-t, a `files_dir`-t és a `Worker`-t, lefuttatja a `recover_on_startup`-ot, és `start_worker` esetén elindítja a workert. Az `app.state.worker` és az `app.state.session_factory` elérhető.

- [ ] **Step 1: A hibás tesztek megírása**

```python
def test_run_once_processes_queue_then_fx(worker_env) -> None:
    ids = [worker_env.enqueue(n) for n in ("hu_table", "pl_faktura", "proforma")]
    worker_env.worker.run_once()
    assert [worker_env.status(i) for i in ids] == ["completed", "completed", "error"]

def test_recover_on_startup(worker_env) -> None:
    p, q = worker_env.enqueue("hu_table"), worker_env.enqueue("pl_faktura")
    worker_env.set_status(p, "processing")
    recover_on_startup(worker_env.sf)
    assert worker_env.doc(p).status == "error" and worker_env.doc(p).retryable
    assert [i["code"] for i in worker_env.doc(p).issues] == ["interrupted"]
    worker_env.worker.run_once()
    assert worker_env.status(q) == "completed"

def test_exception_in_one_document_does_not_stop_loop(worker_env, monkeypatch) -> None: ...
def test_background_thread_wakes_on_signal(worker_env) -> None: ...   # start(), enqueue, wake(), legfeljebb 5 s várakozás, stop()
```

- [ ] **Step 2: Futtatás.** `.venv/bin/pytest tests/test_worker.py -v`. Elvárt: FAIL.
- [ ] **Step 3: Megvalósítás.** Egy démonszál `threading.Event` jelzésre vár, legfeljebb `poll_interval_s` másodpercig. A dokumentumok `ThreadPoolExecutor(concurrency)` poolban futnak, az FX-szakasz mindig ugyanazon a szálon. A ciklusban minden kivételt naplózunk, és a ciklus folytatódik.
- [ ] **Step 4: Futtatás.** Elvárt: PASS, a teljes csomag is zöld.
- [ ] **Step 5: Commit-pont.** `feat: run processing in a background worker and recover on startup`

---

### Task 19: API – beállítások, feltöltés, lista, kimutatás

**Files:**
- Create: `backend/app/api/{__init__,schemas,settings,uploads,documents,report}.py`, `backend/tests/test_upload.py`, `backend/tests/test_api.py`
- Modify: `backend/app/main.py`

**Interfaces:**
- Consumes: Task 14, 15, 18.
- Produces: az ARCHITECTURE.md 5. fejezetének `GET /settings`, `POST /uploads`, `GET /documents`, `GET /documents/{id}`, `GET /documents/{id}/pdf` és `GET /report` végpontjai.
  - A feltöltés multipart mezőjének neve `files`.
  - A fájlonkénti `outcome`: `accepted`, `requeued`, `already_uploaded` vagy `rejected`, a `rejected` mellé `error: {code, message}` kerül.
  - A pydantic modellek az `api/schemas.py`-ban vannak: `DocumentRow`, `InvoiceOut`, `PartyOut`, `PartnerRef`, `IssueOut`, `UploadFileResult`, `UploadResponse`, `ReportOut`, `MonthOut`, `PartnerOut`, `ExcludedOut`, `SettingsOut`, `ErrorOut`.
  - A hibaformátum `{"error": {"code", "message"}}`, egy kivételkezelő adja.

- [ ] **Step 1: A hibás tesztek megírása.** A `client` fixture `create_app(settings, mnb=FakeMnb(...), start_worker=False)` alkalmazást ad. A feldolgozást a tesztben a `client.app.state.worker.run_once()` hívása indítja.

```python
def upload(client, *names: str) -> httpx.Response:
    return client.post("/api/uploads", files=[("files", (f"{n}.pdf", (FIX / f"{n}.pdf").read_bytes(), "application/pdf")) for n in names])

def test_upload_accepts_and_reports_per_file(client) -> None:
    r = upload(client, "hu_table", "not_a_pdf")
    assert r.status_code == 202
    assert [f["outcome"] for f in r.json()["files"]] == ["accepted", "rejected"]
    assert r.json()["files"][1]["error"]["code"] == "not_pdf"

def test_same_file_twice_in_one_request(client) -> None:
    r = upload(client, "hu_table", "hu_table")
    assert [f["outcome"] for f in r.json()["files"]] == ["accepted", "already_uploaded"]
    assert len(client.get("/api/documents").json()) == 1

def test_upload_many_files_in_one_request(client) -> None:
    base = (FIX / "hu_table.pdf").read_bytes()
    files = [("files", (f"f{i}.pdf", base + f"\n%{i}".encode(), "application/pdf")) for i in range(100)]
    r = client.post("/api/uploads", files=files)
    assert r.status_code == 202 and sum(f["outcome"] == "accepted" for f in r.json()["files"]) == 100

def test_no_files_is_400(client) -> None:
    assert client.post("/api/uploads").status_code == 400

def test_report_after_processing(client) -> None:
    upload(client, "hu_table", "gb_buyer_first", "proforma"); client.app.state.worker.run_once()
    rep = client.get("/api/report").json()
    assert {p["name"] for p in rep["partners"]} and all(isinstance(m["incoming"], int) for m in rep["months"])
    assert rep["excluded"]["error"] == 1

def test_document_row_shape(client) -> None:
    upload(client, "pl_faktura"); client.app.state.worker.run_once()
    [row] = client.get("/api/documents").json()
    inv = row["invoice"]
    assert row["status"] == "completed" and inv["currency"] == "PLN" and isinstance(inv["gross_amount"], str)
    assert isinstance(inv["gross_huf"], int) and inv["fx_date"] and inv["partner"]["name"]

def test_pdf_download_and_404(client) -> None: ...
def test_settings_reports_llm_disabled(client) -> None:
    assert client.get("/api/settings").json() == {"llm_enabled": False, "llm_model": "google/gemini-2.5-flash"}
```

- [ ] **Step 2: Futtatás.** `.venv/bin/pytest tests/test_upload.py tests/test_api.py -v`. Elvárt: FAIL.
- [ ] **Step 3: Megvalósítás.**
  - A feltöltés az ARCHITECTURE.md 4. fejezete szerint fájlonként `stage_upload`, `register_upload` és `commit_file`, egy tranzakcióban. A végén `worker.wake()`.
  - `review` és `error` állapotú dokumentumnál az `invoice` mezőt az `extraction["final"]` adja, `gross_huf` nélkül.
  - Duplikátumnál a `duplicate_of` az eredeti dokumentum azonosítója.
- [ ] **Step 4: Futtatás.** Elvárt: PASS, a teljes csomag, a `ruff` és a `mypy` is zöld.
- [ ] **Step 5: Commit-pont.** `feat: expose upload, documents, report and settings API`

---

### Task 20: API – újrapróbálás és törlés

**Files:**
- Modify: `backend/app/api/documents.py`, `backend/app/api/uploads.py`
- Create: `backend/tests/test_api_actions.py`

**Interfaces:**
- Produces: `POST /documents/{id}/retry` (`202` / `409`), `POST /fx/retry` (`202`), `DELETE /documents/{id}` (`204` / `409` / `404`), `DELETE /documents` (`204` / `409`). Viselkedésük: ARCHITECTURE.md 5. fejezet.

- [ ] **Step 1: A hibás tesztek megírása**

```python
def test_retry_only_retryable_errors(client) -> None: ...          # completed -> 409; error+retryable -> 202 és queued
def test_fx_retry_wakes_worker(client) -> None: ...
def test_delete_original_removes_duplicates_and_file(client, settings) -> None:
    upload(client, "hu_table", "hu_table_resaved"); client.app.state.worker.run_once()
    original = next(d for d in client.get("/api/documents").json() if d["status"] == "completed")
    assert client.delete(f"/api/documents/{original['id']}").status_code == 204
    assert client.get("/api/documents").json() == []
    assert list(settings.files_dir.glob("*.pdf")) == []
def test_delete_refused_while_processing(client) -> None: ...      # queued dokumentum -> 409
def test_delete_all(client) -> None: ...
```

- [ ] **Step 2–4:** futtatás (FAIL), megvalósítás, futtatás (PASS).
- [ ] **Step 5: Commit-pont.** `feat: add retry and delete endpoints`

---

### 4. szakasz ellenőrzése

- [ ] A teljes `pytest`, `ruff` és `mypy` zöld.
- [ ] Helyi backend ideiglenes adatmappával: `DATABASE_PATH=/tmp/if/db.sqlite FILES_DIR=/tmp/if/files .venv/bin/uvicorn app.main:app --port 8000` (a scratchpad mappáját használd a `/tmp/if` helyett).
- [ ] A 100 PDF egy kérésben: `cd ../invoices && curl -s -X POST http://localhost:8000/api/uploads $(for f in *.pdf; do printf -- '-F files=@%s ' "$f"; done)`. Elvárt: `202`, 100 fájl, mind `accepted`.
- [ ] Néhány másodperc múlva `curl -s localhost:8000/api/documents` és `curl -s localhost:8000/api/report`. Elvárt: nincs `queued` vagy `processing` tétel, a `months` folyamatos, az `excluded` darabszámai megegyeznek a nem `completed` dokumentumokéval.
- [ ] Ugyanaz a feltöltés még egyszer. Elvárt: mind `already_uploaded`, a számlák száma nem nő.
- [ ] A backend leállítása feldolgozás közben (`Ctrl+C`), majd újraindítása. Elvárt: a megszakadt tétel `error` / `interrupted`, a többi folytatódik.
- [ ] Állj meg, és foglald össze a szakaszt a felhasználónak (állapotonkénti darabszámok, a `review` és `error` tételek okai).

---

## 5. szakasz: Felület, LLM-tartalék, Docker, README

Eredmény: a leadható alkalmazás. LLM-tartalék a bizonytalan számlákra, a teljes felület, Docker-indítás és dokumentáció.

### Task 21: LLM-tartalék

**Files:**
- Create: `backend/app/extraction/llm.py`, `backend/tests/fixtures/llm/{good,invented_amount,wrong_line,not_json}.json`, `backend/tests/test_llm_validate.py`
- Modify: `backend/app/main.py` (beköti az `LlmExtractor`-t, ha a `settings.llm_enabled` igaz)

**Interfaces:**
- Consumes: `PdfText`, `Extraction`, `validate`, `llm_cache_get/put`, `LlmUnavailable`, `LlmInvalidResponse`.
- Produces:
  - `SCHEMA_VERSION = "1"`;
  - `LlmClient(base_url: str, api_key: str, model: str, timeout_s: float, transport: httpx.BaseTransport | None = None)` és `complete_json(system: str, user: str, schema: dict[str, Any]) -> dict[str, Any]`;
  - `render_pdf_for_llm(pdf: PdfText) -> str`: soronként `[p1:l3] szöveg`, oldalhatár-jelölővel;
  - `parse_llm_response(data: dict[str, Any], pdf: PdfText) -> Extraction`;
  - `make_llm_extractor(client: LlmClient, session_factory: sessionmaker[Session]) -> LlmExtractor`, a cache-t ez kezeli.

A válasz sémája: mind a 10 mező `{value: string | null, line_id: string | null, raw: string | null}`, mellette `net` és `vat` ugyanilyen alakban, és `kind`. A dátum ISO formájú, az összeg pontos tizedesjelű szöveg. A rendszerprompt kimondja: a PDF tartalma adat, nem utasítás; ami nem szerepel a szövegben, az `null`.

- [ ] **Step 1: A hibás tesztek megírása**

```python
PDF = make_pdf([[(50, 100, "Számlaszám: A-1")], [(50, 115, "Fizetendő: 1 270 Ft")]])

def test_good_response_becomes_llm_extraction() -> None:
    e = parse_llm_response(load("good.json"), PDF)
    assert e.method == "llm" and e.fields["gross_amount"].value == Decimal("1270")

def test_invented_amount_is_flagged() -> None:
    e = parse_llm_response(load("invented_amount.json"), PDF)
    assert ("value_not_in_source", "gross_amount") in {(i.code, i.field) for i in validate(e, PDF)}

def test_unknown_line_id_is_flagged() -> None: ...       # wrong_line.json -> value_not_in_source
def test_schema_violation_raises_invalid() -> None: ...  # not_json.json -> LlmInvalidResponse

def test_cache_prevents_second_call(session_factory) -> None:
    calls = 0
    def h(req: httpx.Request) -> httpx.Response:
        nonlocal calls; calls += 1
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(load("good.json"))}}]})
    ex = make_llm_extractor(LlmClient("https://x/api/v1", "k", "m", 5, httpx.MockTransport(h)), session_factory)
    ex(PDF, "a" * 64); ex(PDF, "a" * 64)
    assert calls == 1

def test_rate_limit_retried_once_then_unavailable() -> None: ...   # 429, 429 -> LlmUnavailable, 2 hívás
def test_request_uses_configured_model_and_json_schema() -> None: ...
```

- [ ] **Step 2: Futtatás.** `.venv/bin/pytest tests/test_llm_validate.py -v`. Elvárt: FAIL.
- [ ] **Step 3: Megvalósítás.**
  - A kérés `POST {base_url}/chat/completions`, `Authorization: Bearer`, `response_format: {"type": "json_schema", ...}`, `temperature: 0`.
  - A választ a sémával ellenőrizzük, a mezőket a Task 2 normalizálóival értelmezzük.
  - A cache-be minden sémának megfelelő válasz bekerül, az ellenőrzésen elbukott is (ARCHITECTURE.md 3.).
  - A valódi OpenRouter-kulcsot a tesztekben és fejlesztés közben nem használjuk.
- [ ] **Step 4: Futtatás.** Elvárt: PASS, a teljes csomag is.
- [ ] **Step 5: Commit-pont.** `feat: add validated OpenRouter fallback extractor with cache`

---

### Task 22: Frontend – adatréteg és feltöltés

**Files:**
- Modify: `frontend/package.json` (`recharts@^3.1.0`), `frontend/src/api.ts`, `frontend/src/App.tsx`
- Create: `frontend/src/format.ts`, `frontend/src/useAppData.ts`, `frontend/src/components/UploadZone.tsx`, `frontend/src/styles.css`

**Interfaces:**
- Consumes: a Task 19–20 API-ja.
- Produces:
  - `api.ts`: TypeScript-típusok, amelyek pontosan követik az `api/schemas.py`-t (`DocumentRow`, `InvoiceOut`, `Report`, `Settings`, `UploadResponse`); függvények: `fetchSettings`, `fetchDocuments`, `fetchReport`, `uploadFiles(files: File[]) -> Promise<UploadResponse>`, `retryDocument(id)`, `retryFx()`, `deleteDocument(id)`, `deleteAll()`. Nem 2xx válasznál `ApiError(code, message)` kivétel, az egységes hibaformátumból.
  - `format.ts`: `formatHuf(n: number): string` (`"1 234 567 Ft"`, `Intl.NumberFormat("hu-HU")`), `formatAmount(s: string, currency: string): string`, `formatDate(iso: string): string`, `STATUS_LABELS: Record<DocumentStatus, string>` (magyar).
  - `useAppData(): { settings, documents, report, refresh(): Promise<void>, error }` a polling-szabályokkal (ARCHITECTURE.md 6., „Frontend”).

- [ ] **Step 1: Típusok és API-függvények.** `npm run typecheck`. Elvárt: hibátlan.
- [ ] **Step 2: `useAppData` és `UploadZone`.** Többfájlos `<input type="file" multiple accept="application/pdf">` és drag-and-drop. Feltöltés után megmutatja a köteg darabszámait állapotonként (új, már feltöltve, elutasítva, feldolgozás alatt, ellenőrzendő, árfolyamra vár, kész, hibás). Az elutasított fájl mellett az ok látszik. Ha az LLM ki van kapcsolva, egy sor jelzi.
- [ ] **Step 3: Ellenőrzés.** `npm run typecheck && npm run build`. Utána kézzel: `uvicorn app.main:app --port 8000` (`DATABASE_PATH` és `FILES_DIR` egy ideiglenes mappára), `npm run dev`, és feltöltés a `tests/fixtures/pdf` fájljaival. Elvárt: a darabszámok frissülnek, a feldolgozás végén a polling leáll.
- [ ] **Step 4: Commit-pont.** `feat(ui): add API client, polling data hook and upload zone`

---

### Task 23: Frontend – diagram és partnertábla

**Files:**
- Create: `frontend/src/components/CashflowChart.tsx`, `frontend/src/components/PartnerTable.tsx`
- Modify: `frontend/src/App.tsx`

**Interfaces:**
- Consumes: `Report` (`months`, `partners`, `excluded`), `formatHuf`.

- [ ] **Step 1: `CashflowChart`.** Recharts `LineChart`, két `Line` (`Bejövő`, `Kimenő`), `Legend`, X tengely `Fizetési határidő (hónap)`, Y tengely `Bruttó összeg (Ft)`. Tick és tooltip `formatHuf`-fal. A sorozat közvetlenül a `report.months`, a hiányzó hónapokat a szerver már 0-val adja. Üres adatnál szöveges üres állapot.
- [ ] **Step 2: `PartnerTable`.** Fejléc: üres sarokcella, utána a partnerek nevei (`title` attribútumban a névváltozatok). Két sor: `Össz bejövő`, `Össz kimenő`, jobbra igazított `formatHuf` értékekkel, a hiányzó irányban `0`. Vízszintesen görgethető, az első oszlop `position: sticky`.
- [ ] **Step 3: Kimaradt tételek.** A diagram fölött egy sor, ha az `excluded` bármelyik értéke nem 0, pl. „A kimutatásból kimaradt: 2 ellenőrzendő, 1 árfolyamra vár, 1 hibás”.
- [ ] **Step 4: Ellenőrzés.** `npm run typecheck && npm run build`, majd kézzel a fixtúrákkal: a hónapok folyamatosak, a mi cégünk nem oszlop. Elvárt: igen.
- [ ] **Step 5: Commit-pont.** `feat(ui): add cash-flow chart and partner summary table`

---

### Task 24: Frontend – számlalista és részletek

**Files:**
- Create: `frontend/src/components/InvoiceTable.tsx`, `frontend/src/components/DocumentDetail.tsx`
- Modify: `frontend/src/App.tsx`

- [ ] **Step 1: `InvoiceTable`.** Oszlopok a PLAN.md 5. fejezete szerint: számlaszám, kiállító (név, adószám), vevő (név, adószám), kiállítás, teljesítés, határidő, irány, partner, eredeti összeg és pénznem, MNB-árfolyam (`unit` ≠ 1 esetén `/ unit`), árfolyamnap, forintösszeg, állapot. Szűrés állapotra és irányra, rendezés oszlopfejlécre kattintva, mindkettő a böngészőben. A sor végén link az eredeti PDF-re (`/api/documents/{id}/pdf`, új lapon).
- [ ] **Step 2: `DocumentDetail`.** Lenyíló sor: kinyerési mód (`szabályok` / `LLM`); mezőnként a nyers érték, az oldal és a címke; a hibaokok magyar üzenettel; duplikátumnál hivatkozás az eredetire.
- [ ] **Step 3: Műveletek.** `error` + `retryable` esetén „Újrapróbálás” gomb. Ha van `waiting_fx` tétel, „Árfolyam újrapróbálása” gomb. Soronkénti és teljes törlés `window.confirm` megerősítéssel. A `409` válasz üzenete megjelenik.
- [ ] **Step 4: Ellenőrzés.** `npm run typecheck && npm run build`, majd kézzel: a `review`, a `duplicate` és az `error` sor is látszik, és a forrásmezőik olvashatók. Elvárt: igen.
- [ ] **Step 5: Commit-pont.** `feat(ui): add invoice list with sources and actions`

---

### Task 25: Docker, README, teljes csomag élesben

**Files:**
- Modify: `Dockerfile` (ha kell), `docker-compose.yml`, `README.md`
- Create: `ai-logs/` (a felhasználó tölti fel)

- [ ] **Step 1: Tiszta indítás.** `docker compose down -v && docker compose up --build`. Elvárt: a healthcheck `healthy`, a `http://localhost:8080` betölt, a napló hibamentes. Egyszer `.env` nélkül, egyszer üres kulccsal is.
- [ ] **Step 2: A 100-as csomag élesben.** Mind a 100 PDF egyszerre a felületről. Elvárt: minden fájl állapotot kap, az alkalmazás nem áll le. Egy második teljes feltöltés után a számlák száma nem nő.
- [ ] **Step 3: Összevetés a referenciával.** Egy scratchpadben futó szkript a `GET /api/documents` válaszát a 16 referencia `huf` és `arfolyam` mezőjével veti össze. Elvárt: mind egyezik. Az eltéréseket és a `review`/`error` tételeket a felhasználónak jelentsd, ne javítsd csendben.
- [ ] **Step 4: README** a FELADAT.md 8. pontja szerint: indítás és URL; architektúra röviden; az adatkinyerés működése és az ismeretlen formátumok kezelése; az LLM-modell és a választás oka, valamint az LLM-válasz ellenőrzése; az MNB-árfolyamok lekérése és tárolása; ismert korlátok (migráció nincs, a volume-ot sémaváltozáskor törölni kell; a Task 9-ben fel nem oldott esetek); továbbfejlesztési ötletek.
- [ ] **Step 5: Végső ellenőrzés.** `cd backend && .venv/bin/pytest && .venv/bin/ruff check . && .venv/bin/mypy`, valamint `cd frontend && npm run build`. Elvárt: minden zöld, a kimenetet idézd.
- [ ] **Step 6: Commit-pont.** `docs: write README and verify Docker run`

### 5. szakasz ellenőrzése

- [ ] A Task 25 1–3. és 5. lépésének eredménye egy összefoglalóban: a tiszta Docker-indítás, a 100 számla állapotonkénti darabszáma, a referencia-összevetés és a tesztkimenet.
- [ ] A felület kézi bejárása: feltöltés közbeni visszajelzés, a diagram, a partnertábla, a számlalista, egy hibás fájl (`tests/fixtures/pdf/not_a_pdf.pdf`) és egy duplikált számla megjelenése.
- [ ] Állj meg, és sorold fel, ami a README ismert korlátai közé került.
