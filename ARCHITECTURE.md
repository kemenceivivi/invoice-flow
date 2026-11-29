# InvoiceFlow – technikai architektúra

A [PLAN.md](PLAN.md) döntéseire épül, azokat nem ismétli. Ez a dokumentum azt rögzíti, hogyan kapcsolódnak össze a részek: komponensek és határaik, táblák és mezők, adatáramlás, API, állapotok és hibakezelés.

Egy Docker image, egy folyamat: a FastAPI szolgálja ki az API-t és a lefordított frontendet, ugyanebben a folyamatban fut a háttérfeldolgozó is. A tartós adat (SQLite és az eredeti PDF-ek) a `/data` named volume-on van.

---

## 1. Komponensek

```
  böngésző (React)
        │  REST /api/*
        ▼
  api/            vékony réteg: kérés ellenőrzése, válaszmodellek, hibaformátum
        │
        ├──► processing/queue      háttérfeldolgozó (szál + korlátos pool)
        │          │
        │          ▼
        │    processing/pipeline   egy dokumentum feldolgozása, a lépések sorrendje
        │          │
        │          ├── pdf/          PDF → oldalak, sorok, szavak koordinátákkal
        │          ├── extraction/   szabályok, LLM-tartalék, ellenőrzés
        │          ├── domain/       saját cég, partner-kulcs, duplikátumkulcs
        │          └── fx/           MNB-kliens, árfolyamtár, átváltás
        │
        ├──► report/aggregate      tiszta függvények: havi idősor, partnerösszesítő
        │
        └──► db/                   modellek, session, lekérdezések
```

Függőségi szabály: a `pdf/`, `extraction/`, `domain/`, `fx/rates` kiválasztó logikája és a `report/` nem ismeri az adatbázist és a HTTP-t; bemenetük és kimenetük egyszerű adatosztály. Adatbázist csak a `processing/`, az `api/` és a `db/` használ. Így a három kötelező tesztterület (kinyerés, árfolyam-kiválasztás, aggregálás) adatbázis és hálózat nélkül tesztelhető.

| Komponens | Felelősség | Fő interfész |
|---|---|---|
| `pdf/text.py` | PDF megnyitása, szöveg és szókoordináták oldalanként, sorokba rendezve, stabil sorazonosítóval (`p2:l17`) | `read_pdf(path) -> PdfText`; `PdfReadError(code)` hibás, titkosított vagy szöveg nélküli fájlra |
| `extraction/rules.py` | Címkekeresés, jelöltek, döntés mezőnként | `extract_rules(pdf) -> Extraction` |
| `extraction/llm.py` | Strukturált szöveg küldése, JSON-sémás válasz, cache | `extract_llm(pdf, client, cache) -> Extraction` |
| `extraction/validate.py` | A PLAN.md ellenőrzései, mindkét kinyerőre ugyanaz | `validate(extraction, pdf) -> list[Issue]` |
| `domain/company.py` | Saját cég felismerése, irány, partner kiválasztása | `classify(extraction) -> Direction \| Issue` |
| `domain/partners.py` | Adószám normalizálása partnerkulccsá | `tax_key(raw, country_hint) -> TaxKey \| None` |
| `domain/dedup.py` | Duplikátumkulcs, eltérések összevetése | `dedup_key(...)`, `diff(existing, new) -> list[str]` |
| `fx/mnb_client.py` | SOAP-kérés, a belső XML feldolgozása | `get_rates(currency, start, end) -> list[Rate]`, `get_currencies()` |
| `fx/rates.py` | Lefedettség, hiányzó intervallumok, kiválasztás, kerekítés | `missing_ranges(...)`, `select_rate(...)`, `to_huf(...)` |
| `processing/pipeline.py` | Egy dokumentum: olvasás → kinyerés → döntés → mentés | `process_document(doc_id)` |
| `processing/queue.py` | Munkák felvétele, párhuzamosság, FX-szakasz indítása | `Worker.start()`, `Worker.wake()` |
| `report/aggregate.py` | Havi sor üres hónapokkal, partneroszlopok | `monthly_series(rows)`, `partner_totals(rows)` |

### Kinyerés eredménye

A két kinyerő azonos szerkezetet ad vissza, így az ellenőrzés és a felület sem tudja, melyikből jött az adat.

```
Extraction
  method: "rules" | "llm"
  fields: { invoice_number, issuer_name, issuer_tax_id, buyer_name, buyer_tax_id,
            issue_date, fulfillment_date, due_date, currency, gross_amount }
     ↳ mindegyik: Field { value, raw, page, line_id, label, bbox? }
  totals: { net?, vat? }          a bruttó számtani ellenőrzéséhez
  issues: [ Issue { code, field?, severity, message } ]
```

`severity` három értékű, ebből következik a dokumentum állapota:

| Súlyosság | Példa | Következmény |
|---|---|---|
| `fatal` | F1, F2, F8, F10; a saját cég adószáma és neve sehol sem szerepel a szövegben (F9) | `error`, LLM nem fut |
| `uncertain` | hiányzó vagy ütköző mező, bruttó ≠ nettó + ÁFA, F3, F5, F6, F11, P1; a saját cég szerepel, de a szerepköre nem dönthető el | LLM-tartalék, ha be van kapcsolva; ha utána is fennáll: `review` |
| `info` | F4 forintos sor figyelmen kívül hagyva, F6 számított határidő | nincs hatása, a részleteknél látszik |

Ha az LLM eredménye is elbukik, a kevesebb `uncertain` hibát tartalmazó eredmény marad meg, a másik a `documents.extraction` mezőben visszanézhető.

---

## 2. Mappaszerkezet

A PLAN.md 3. fejezetének szerkezete érvényes, ezekkel a változtatásokkal:

| Változás | Ok |
|---|---|
| `api/invoices.py` helyett `api/documents.py` | A lista dokumentumokat mutat (függő, hibás, duplikált tételt is), nem csak elfogadott számlát. |
| Új: `api/schemas.py` | A válaszmodellek egy helyen, a frontend típusai ezt követik. |
| Új: `app/storage.py` | PDF mentése hash alapján, atomikus átnevezéssel, törlése. |
| Új: `api/settings.py` | `GET /api/settings`: a felület ebből tudja, hogy az LLM be van-e kapcsolva. |
| Új: `frontend/src/components/DocumentDetail.tsx` | A kinyerési mód, a mezők forrása és az okok egy lenyíló panelben. |
| Új: `frontend/src/useAppData.ts` | Betöltés, frissítés és polling egy helyen. |
| `tests/` bővül: `test_normalize.py`, `test_upload.py`, `test_llm_validate.py`, `fixtures/` | `fixtures/pdf/` generált PDF-ek, `fixtures/make_pdfs.py` a generátor, `fixtures/mnb/` és `fixtures/llm/` rögzített válaszok. |

Új függőségek: `pdfplumber`, `sqlalchemy`, `httpx` (futásidőben is), `python-multipart` (a FastAPI fájlfeltöltéséhez). Fejlesztéshez: `reportlab` a teszt-PDF-ek generálásához. Frontend: `recharts`.

---

## 3. Adatmodell

SQLite, WAL módban, `busy_timeout` beállítással, mert a feltöltő kérés és a háttérszálak egyszerre írhatnak. A sémát induláskor a `create_all` hozza létre; migrációs eszköz nincs, sémaváltozáskor a volume-ot törölni kell (README, ismert korlát). Pénz: `Decimal` → `TEXT`, forintösszeg: `INTEGER`. Dátum: ISO `TEXT`.

### `documents` – egy feltöltött fájl

| Mező | Típus | Megjegyzés |
|---|---|---|
| `id` | INTEGER PK | |
| `sha256` | TEXT UNIQUE NOT NULL | bájtra azonos fájl szűrése |
| `filename` | TEXT | csak megjelenítésre |
| `size_bytes` | INTEGER | |
| `batch_id` | TEXT | feltöltési kérésenként egy UUID |
| `status` | TEXT CHECK | `queued`, `processing`, `review`, `waiting_fx`, `completed`, `duplicate`, `error` |
| `retryable` | BOOLEAN | csak `error` esetén értelmes |
| `issues` | JSON | `[{code, message, field?}]`: hibaok, ellenőrzendő okok, FX-várakozás oka, duplikátum-eltérések |
| `extraction` | JSON NULL | a végleges `Extraction`, és ha volt, a másik kinyerő eredménye |
| `extraction_method` | TEXT NULL | `rules` / `llm` |
| `processor_version` | TEXT | a kinyerő verziója a feldolgozás idején |
| `attempts` | INTEGER | |
| `invoice_id` | FK → `invoices.id` NULL | `waiting_fx`, `completed` és `duplicate` esetén kitöltött |
| `created_at`, `updated_at` | TEXT | |

A fájl útvonala nem kerül a táblába: `/data/files/<sha256>.pdf`.

### `invoices` – elfogadott, egyedi bizonylat

| Mező | Típus | Megjegyzés |
|---|---|---|
| `id` | INTEGER PK | |
| `invoice_number` | TEXT | ahogy a számlán áll |
| `invoice_number_key` | TEXT | szóközök levágva, nagybetűsítve, belső írásjelek megtartva |
| `issuer_name`, `issuer_tax_id`, `issuer_tax_key` | TEXT | nyers és normalizált adószám |
| `buyer_name`, `buyer_tax_id`, `buyer_tax_key` | TEXT | |
| `issue_date`, `fulfillment_date`, `due_date` | TEXT | |
| `currency` | TEXT | ISO 4217 |
| `gross_amount` | TEXT | `Decimal`, előjeles (F7) |
| `direction` | TEXT CHECK | `incoming` / `outgoing` |
| `partner_id` | FK → `partners.id` | |
| `partner_name` | TEXT | a partner neve ezen a számlán |
| `fx_rate`, `fx_unit`, `fx_date`, `gross_huf` | NULL amíg `waiting_fx` | HUF esetén 1, 1, teljesítés napja |

Egyedi kulcs: `(issuer_tax_key, invoice_number_key)`. Index: `due_date`, `partner_id`.

Az eredeti dokumentum az, amelyik az `invoice_id`-ra hivatkozik és nem `duplicate`. Egy számlának így pontosan egy eredeti és tetszőleges számú duplikált dokumentuma lehet, körkörös idegen kulcs nélkül.

### `partners`

| Mező | Típus | Megjegyzés |
|---|---|---|
| `id` | INTEGER PK | |
| `tax_key` | TEXT UNIQUE | pl. `HU14829375`, `DE123456789` |
| `country`, `tax_kind` | TEXT | `hu`, `eu_vat`, `other` |

A megjelenített név és a névváltozatok nincsenek külön tárolva: lekérdezéskor az `invoices.partner_name` gyakoriságából számoljuk, így egy törlés után sem marad elavult név.

### `exchange_rates`, `rate_coverage`, `llm_results`

| Tábla | Mezők | Kulcs |
|---|---|---|
| `exchange_rates` | `currency`, `date`, `rate` (TEXT), `unit` | PK `(currency, date)` |
| `rate_coverage` | `currency`, `start_date`, `end_date` | beszúráskor az átfedő és szomszédos intervallumokat összevonjuk |
| `llm_results` | `sha256`, `model`, `schema_version`, `response` (JSON), `created_at` | PK `(sha256, model, schema_version)` |

Az `llm_results` minden sémának megfelelő választ tárol, akkor is, ha az ellenőrzésen elbukott; újrapróbáláskor és ismételt feltöltéskor nem hívjuk újra a modellt. A dokumentumok törlése ezt a két árfolyamtáblát és az LLM-cache-t nem érinti.

---

## 4. Adatáramlás

### Feltöltés (`POST /api/uploads`)

1. A kérés fájljait egyenként egy ideiglenes fájlba írjuk, közben számoljuk a hash-t. Méretkorlát fájlonként (`MAX_UPLOAD_MB`), a tartalom elején `%PDF-` ellenőrzés; ami nem felel meg, az nem kerül a táblába, csak a válaszban kap hibát.
2. Fájlonként egy tranzakció:
   - új hash: átnevezés `/data/files/<sha256>.pdf`-re, `documents` sor `queued` állapotban;
   - ismert hash, `error` és `retryable`: visszakerül `queued`-ba, `attempts + 1`;
   - ismert hash, minden más állapot: nem jön létre új sor, a válasz a meglévő dokumentumot adja vissza „már feltöltve” jelzéssel.
3. A válasz `202`, fájlonként `{filename, document_id, outcome, status}`. Utána `Worker.wake()`.

A kérés nem vár a feldolgozásra. Ha a böngészőt bezárják, a már átvett fájlok feldolgozása folytatódik.

### Feldolgozás (háttér)

```
Worker szál (ébresztés: wake() vagy 5 s-onként)
  │
  ├─ amíg van queued: felvesz legfeljebb WORKER_CONCURRENCY dokumentumot
  │    (UPDATE ... SET status='processing' WHERE id=? AND status='queued')
  │    és a poolban futtatja: process_document(id)
  │
  └─ ha elfogyott a queued: FX-szakasz az összes waiting_fx számlára
```

`process_document`:

1. `read_pdf` → `PdfReadError` esetén `error` (nem újrapróbálható).
2. `extract_rules` → `validate` → `classify`.
3. Ha van `uncertain` probléma és be van kapcsolva az LLM: `llm_results` cache, ha nincs találat, hívás; utána ugyanaz az ellenőrzés és besorolás.
4. Döntés a 1. fejezet táblázata szerint. Ha elfogadható:
   - egy tranzakcióban: partner beszúrása vagy megkeresése `tax_key` szerint, `invoices` beszúrása, dokumentum `waiting_fx`;
   - az egyedi kulcs ütközésekor visszagörgetés, majd a dokumentum `duplicate` lesz, `invoice_id` a meglévőre mutat, és a `diff` eltérései (bruttó, pénznem, dátumok, vevő) az `issues` mezőbe kerülnek.

A duplikációszűrést az adatbázis egyedi kulcsa biztosítja, nem egy előzetes lekérdezés, így két párhuzamos szál sem hozhat létre két számlát.

### Árfolyam (FX-szakasz)

Mindig egy szál futtatja, a kötegek közötti összehangolás ezért nem igényel zárolást.

1. A `waiting_fx` számlákat pénznem szerint csoportosítjuk. HUF: azonnal `completed`. Jövőbeli vagy mai, még jegyzés nélküli teljesítési nap: marad `waiting_fx`.
2. Devizánként: szükséges intervallum = `[min(teljesítés) − 10 nap, max(teljesítés)]`; ebből levonjuk a `rate_coverage` szerint lefedett részt; a maradék szakaszokra egy-egy `GetExchangeRates` kérés.
3. Érvényes válasz után egy tranzakcióban: árfolyamok `INSERT OR IGNORE`, lefedettség bővítése legfeljebb a tegnapi napig (vagy a mai napig, ha a mai jegyzés már benne van).
4. `select_rate`: a teljesítés napján vagy előtte lévő utolsó jegyzés, ha a köztes napok lefedettek. Ha a 10 napos visszatekintésben nincs jegyzés, az ablakot duplázzuk a `GetDateInterval` alsó határáig.
5. `to_huf` → `invoices.fx_*` kitöltése, dokumentum `completed`.

Ismeretlen deviza (F10): a `GetCurrencies` listáját folyamatonként egyszer kérjük le, memóriában tartjuk. Ha a deviza nincs benne, a dokumentum `error`, az `invoices` sora törlődik.

### Kimutatás (`GET /api/report`)

Minden kérésnél a `completed` számlákból számoljuk, előre számolt összesítő nincs. Néhány száz számlánál ez gyors, és a kimutatás soha nem tér el az adatoktól. A `report/aggregate.py` tiszta függvényei sorokat kapnak, nem lekérdezést.

---

## 5. API

Minden végpont `/api` alatt, JSON. Pénzösszeg az eredeti pénznemben `string` (`"1234.56"`), forintban `integer`. Hibaformátum: `{"error": {"code": "...", "message": "..."}}`, a `message` magyar, megjeleníthető.

| Metódus, útvonal | Leírás | Válasz |
|---|---|---|
| `GET /health` | Meglévő, Docker healthcheck | `200` / `503` |
| `GET /settings` | `{llm_enabled, llm_model}` | `200` |
| `POST /uploads` | `multipart/form-data`, `files[]` | `202` `{batch_id, files: [...]}` |
| `GET /documents` | Minden dokumentum a listához, számlamezőkkel, ha vannak | `200` `[DocumentRow]` |
| `GET /documents/{id}` | `DocumentRow` + `extraction` (forrás, mód, okok) | `200` / `404` |
| `GET /documents/{id}/pdf` | Az eredeti fájl, `application/pdf`, `inline` | `200` / `404` |
| `POST /documents/{id}/retry` | `error` + `retryable` → `queued` | `202` / `409` |
| `POST /fx/retry` | Az FX-szakasz azonnali indítása | `202` |
| `DELETE /documents/{id}` | Egy dokumentum törlése | `204` / `409` |
| `DELETE /documents` | Minden dokumentum és számla törlése | `204` / `409` |
| `GET /report` | Diagram és partnertábla | `200` |

```
DocumentRow
  id, filename, status, retryable, issues[], extraction_method, created_at
  invoice?: { invoice_number, issuer {name, tax_id}, buyer {name, tax_id},
              issue_date, fulfillment_date, due_date, direction,
              partner {id, name}, currency, gross_amount,
              fx_rate?, fx_unit?, fx_date?, gross_huf? }
  duplicate_of?: document_id

Report
  months:   [{ month: "2026-03", incoming: 0, outgoing: 1250000 }]
  partners: [{ id, name, name_variants[], incoming, outgoing }]   forgalom szerint csökkenő
  excluded: { review, waiting_fx, error }                         darabszám
```

A `review` és `error` dokumentumoknál az `invoice` mezőt a kinyert, de el nem fogadott értékekből töltjük ki, `gross_huf` nélkül, hogy a listában látszódjon, mit olvastunk ki.

Törlés: `queued` vagy `processing` dokumentumra, illetve teljes törlésnél futó feldolgozás közben `409`. Az eredeti dokumentum törlése a számlát és annak duplikált dokumentumait is törli, a partner nélküli partnersorokkal együtt, egy tranzakcióban. A PDF-fájlok a sikeres commit után törlődnek.

---

## 6. Állapotkezelés

### Dokumentum

```
                 ┌──────────── retry ────────────┐
                 ▼                               │
  upload ──► queued ──► processing ──┬──► error ─┘ (csak retryable)
                                     ├──► review
                                     ├──► duplicate
                                     └──► waiting_fx ──► completed
                                            ▲   │
                                            └───┘ MNB-hiba, jövőbeli dátum
```

- Induláskor a `processing` állapotú dokumentumok `error` állapotba kerülnek `interrupted` kóddal, `retryable = true`. A `queued` dokumentumokat a worker automatikusan folytatja, a `waiting_fx` számlákat az első FX-szakasz.
- `review` és `duplicate` végállapot (kézi javítás nincs az MVP-ben).
- A kimutatásban csak `completed` szerepel; a lista mindent mutat.

### Frontend

Nincs külön állapotkezelő könyvtár. A `useAppData` hook tárolja a `settings`, `documents` és `report` adatot, és frissíti őket:

- betöltéskor mindhármat lekéri;
- amíg van `queued` vagy `processing` dokumentum, 2 másodpercenként lekéri a `documents` és a `report` adatot, utána leáll;
- feltöltés, törlés és újrapróbálás után azonnal frissít.

Az `UploadZone` a feltöltési válasz `document_id`-it tartja meg, és a lekért listából számolja a köteg darabszámait állapotonként. A számlalista szűrése és rendezése a böngészőben történik, a szerver a teljes listát adja.

---

## 7. Hibakezelés

| Hol | Mi történik | Eredmény |
|---|---|---|
| Feltöltés, egy fájl | nem PDF, túl nagy, írási hiba | A fájl hibát kap a válaszban, a többi fájl feldolgozása folytatódik. |
| Feltöltés, egész kérés | nincs fájl, hibás multipart | `400` |
| PDF olvasása | sérült, titkosított, nincs szöveg | `error`, nem újrapróbálható |
| Kinyerés | `fatal` / `uncertain` | lásd 1. fejezet |
| LLM | időtúllépés, `429`/`5xx` (egy újrapróbálás után), nem sémának megfelelő válasz | `error`, `llm_unavailable` vagy `llm_invalid_response`, újrapróbálható; a szabályalapú eredmény az `extraction` mezőben marad |
| MNB | hálózati hiba, időtúllépés, SOAP-hiba, feldolgozhatatlan XML (két újrapróbálás után) | `waiting_fx`, az ok az `issues` mezőben; lefedettség nem bővül |
| Váratlan kivétel a pipeline-ban | bármi | `error`, `internal`, újrapróbálható; a stack trace a naplóba kerül, a felületre csak a kód |
| Váratlan kivétel a worker ciklusban | bármi | naplózva, a ciklus folytatódik |
| API | váratlan kivétel | `500` az egységes hibaformátumban |

Időkorlátok: LLM `LLM_TIMEOUT_S` (alapértelmezés 60), MNB `MNB_TIMEOUT_S` (15). A napló a stdout-ra megy, soronként a dokumentum azonosítójával, a `docker compose logs` így közvetlenül olvasható.

---

## 8. Konfiguráció

| Változó | Alapértelmezés | |
|---|---|---|
| `DATABASE_PATH` | `/data/invoiceflow.db` | meglévő |
| `FILES_DIR` | `/data/files` | |
| `STATIC_DIR` | `/app/static` | meglévő |
| `OPENROUTER_API_KEY` | üres → LLM kikapcsolva | |
| `OPENROUTER_MODEL` | `openai/gpt-4.1-mini` | |
| `LLM_BASE_URL` | `https://openrouter.ai/api/v1` | |
| `LLM_TIMEOUT_S` | `60` | |
| `LLM_MAX_CALLS_PER_DAY` | `200` | kérés naponta (UTC), `0`: egy sem |
| `MNB_URL` | `http://www.mnb.hu/arfolyamok.asmx` | |
| `MNB_TIMEOUT_S` | `15` | |
| `WORKER_CONCURRENCY` | `3` | |
| `MAX_UPLOAD_MB` | `20` | fájlonként |

A `docker-compose.yml` `env_file` bejegyzése `required: false`, így `.env` nélkül is elindul. A `config.py` egy `Settings` objektumban olvassa be a változókat induláskor.

---

## 9. A megvalósításra hagyott részletek

- A címkeszótár tartalma és a jelöltek pontozása.
- Az LLM prompt szövege és a JSON-séma pontos alakja (a mezők az `Extraction` szerkezetét követik).
- A generált teszt-PDF-ek konkrét tartalma, a PLAN.md 6. fejezetében felsorolt esetek szerint.
- A felület megjelenése (a PLAN.md 5. fejezete a tartalmat és a sorrendet rögzíti).
