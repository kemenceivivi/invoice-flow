# InvoiceFlow

Webalkalmazás, amely a feltöltött PDF-számlákból kinyeri a számlaadatokat, az MNB hivatalos árfolyamával forintra váltja őket, és fizetési határidő szerinti cash-flow kimutatást készít: havi vonaldiagramot, partnerenkénti összesítőt és ellenőrizhető számlalistát.

A cégünk a Nordwind Solutions Kft. (`26481937-2-43`, `HU26481937`). Bejövő a számla, ha mi vagyunk a vevő, és kimenő, ha mi állítottuk ki.

![alt text](image.png)

## Indítás

```bash
docker compose up --build
```

Ezután nyisd meg: **http://localhost:8080**. Dockeren kívül nem kell semmit telepíteni.

Az LLM-tartalék nem kötelező. Ha be szeretnéd kapcsolni, másold le a `.env.example` fájlt `.env` néven, és add meg benne az `OPENROUTER_API_KEY` értékét. Kulcs nélkül is elindul az alkalmazás, csak a szabályalapú kinyeréssel dolgozik; a felület jelzi, hogy az LLM ki van kapcsolva. A többi beállítás (modell, időkorlátok, párhuzamosság, fájlméret-korlát) a `.env.example`-ben látható, alapértelmezéssel.

Az adatbázis és a feltöltött PDF-ek a `invoiceflow-data` Docker-volume-on vannak, így újraindítás után is megmaradnak. A teljes törléshez: `docker compose down -v`.

### Használat

1. A **Feltöltés** mezőbe húzz be egy vagy több PDF-et; a teljes 100-as csomag is mehet egyszerre. A feltöltő kötegenként mutatja, mennyi az új, a már feltöltött, az elutasított, a feldolgozás alatti, az ellenőrzendő, az árfolyamra váró, a kész és a hibás tétel. Az elutasított fájl mellett az ok is látszik.
2. A feldolgozás a háttérben fut, az oldal magától frissül, amíg tart.
3. A **diagram** és a **partnertábla** csak a kész (`completed`) számlákból számol. Ha valami kimaradt (ellenőrzendő, árfolyamra vár, hibás), a diagram fölött egy sor jelzi.
4. A **számlalistában** minden dokumentum látszik, szűrhető állapotra és irányra, és bármelyik oszlop szerint rendezhető. A „Részletek” megmutatja, hogy a kinyerés szabályokkal vagy LLM-mel történt, és mezőnként a forrást: a nyers szöveget, az oldalt, a sort és a címkét. Innen nyitható meg az eredeti PDF is. A hibás tételek újrapróbálhatók, és van egyedi és teljes törlés is.

### Fejlesztői parancsok

```bash
cd backend
python3.12 -m venv .venv && .venv/bin/pip install -e '.[dev]'
.venv/bin/pytest && .venv/bin/ruff check . && .venv/bin/mypy

cd ../frontend
npm install && npm run build
```

Helyi futtatás Docker nélkül: `DATABASE_PATH=../data/db.sqlite FILES_DIR=../data/files .venv/bin/uvicorn app.main:app --port 8000` a `backend` mappában, és `npm run dev` a `frontend` mappában (a Vite az `/api` kéréseket a 8000-es portra továbbítja).

A tesztek nem hívnak valódi LLM-et vagy MNB-t: rögzített válaszokkal és hamis kliensekkel dolgoznak (`httpx.MockTransport`). A `tests/fixtures/pdf` alatti 24 teszt-PDF-et a `python -m tests.fixtures.make_pdfs` generálja, kitalált cégadatokkal. A valódi mintaszámlák (`invoices/`) és a kézi referenciaadatok (`backend/tests/data/expected_invoices.json`) nincsenek a repóban. Ha jelen vannak, a `tests/test_regression_local.py` ezekkel is összeveti a kinyerést.

## Architektúra röviden

Egyetlen konténer, egyetlen FastAPI-folyamat. Ez szolgálja ki a REST API-t (`/api/...`), a lefordított React-frontendet és a háttérfeldolgozót.

```
böngésző (React, Recharts)
   │ REST /api
   ▼
api/            kérés-ellenőrzés, válaszmodellek, egységes hibaformátum
processing/     háttérszál: dokumentumok korlátos poolban, utána FX-szakasz
   ├─ pdf/          PDF → oldalak, sorok, oszlopszegmensek, stabil sorazonosító (p2:l17)
   ├─ extraction/   címkeszótár, értékkeresés, mezőválasztás, ellenőrzés, LLM-tartalék
   ├─ domain/       saját cég, irány, partnerkulcs, duplikátumkulcs
   └─ fx/           MNB SOAP-kliens, árfolyam-kiválasztás, kerekítés
report/         tiszta függvények: havi idősor, partnerösszesítő
db/             SQLite (WAL), SQLAlchemy-modellek, lekérdezések
```

A `pdf/`, `extraction/`, `domain/`, `fx/rates.py` és `report/` modulok nem ismerik az adatbázist és a hálózatot. Bemenetük és kimenetük egyszerű adatosztály, így a három kötelező tesztterület (adatkinyerés, árfolyam-kiválasztás, aggregálás) adatbázis és hálózat nélkül tesztelhető.

Egy dokumentum útja: `queued` → `processing` → `review` / `error` / `duplicate` / `waiting_fx` → `completed`.

- **Feltöltés:** a fájl fájlonként, hash-eléssel egy ideiglenes helyre kerül, onnan `<sha256>.pdf` néven a fájltárba. Ugyanaz a fájl másodszor nem jön létre újra. A feltöltő kérés nem vár a feldolgozásra (`202`).
- **Duplikátum:** két különböző fájl is lehet ugyanaz a számla. Ilyenkor a kiállító adószáma és a számlaszám alapján az adatbázis egyedi kulcsa dönt, így párhuzamos feldolgozásnál sem keletkezhet két számla. Ha a második példány eltér (például más a végösszeg), figyelmeztetést kap.
- **Újraindítás:** ha a konténer feldolgozás közben áll le, az ott maradt tételek induláskor „megszakadt” hibát kapnak, és újrapróbálhatók. A sorban álló tételek maguktól folytatódnak.

## Az adatkinyerés működése

A kinyerés elsősorban **szabályalapú**, determinisztikus és visszakereshető. Nem épül fájlnévre, kiállítóra vagy sablonra.

1. **PDF olvasása:** a `pdfplumber` a szavakat koordinátákkal adja. Ezekből sorok lesznek, a soron belüli nagyobb résnél pedig oszlopszegmensek. A sorazonosító (`p1:l3`) minden kinyert értéknél megmarad forrásként. A sérült, jelszóval védett és a szöveg nélküli (szkennelt) PDF hibát kap, az okkal.
2. **Címkeszótár hét nyelven** (magyar, angol, német, francia, spanyol, olasz, lengyel): számlaszám, dátumok, fizetendő, végösszeg, nettó, ÁFA, áthozat, eladó, vevő, adószám, fizetési feltétel, jóváíró, díjbekérő, árfolyamsor. A címkét kis- és nagybetűtől, ékezettől és írásjeltől függetlenül, csak egész szavakra illesztjük. Átfedésnél a hosszabb címke nyer.
3. **Érték a címke mellett:** a keresés a címke utáni szövegben indul, utána a jobbra eső oszlopban folytatódik, végül legfeljebb három sorral lejjebb, ugyanabban az oszlopban. A következő címkénél megáll. A kétnyelvű, összevont címke („Kiállítás dátuma / Invoice date”) egynek számít.
4. **Dokumentumszintű formátum:** a szám- és dátumformátumot (tizedesvessző vagy -pont; nap/hónap sorrend) az egész dokumentum egyértelmű értékeiből határozzuk meg, és ezt alkalmazzuk a kétértelműekre is.
5. **Mezőnkénti döntés:**
   - **Felek:** a kiállító és a vevő a címkézett blokkokból jön. Ha csak vevőcímke van, a kiállító a fejlécből. Közösségi vagy magyar adószám előnyt élvez.
   - **Végösszeg:** a fizetendő-címke előnyt élvez a végösszeg-címkével szemben. A nettó, az ÁFA, az áthozat és a forintos átszámítás sorait kizárjuk. Az azonos értékek egynek számítanak. Több eltérő érték közül csak az fogadható el, amelyik egyenlő a nettó és az ÁFA összegével, különben a mező bizonytalan.
   - **Különleges esetek:** a jóváíró számla negatív összeggel számít, a díjbekérő „nem számla”. Fizetési határidő hiányában a fizetési feltételből (például „15 nap”) számolunk, és ezt megjelöljük.
6. **Ellenőrzés:** mindkét kinyerőre ugyanaz fut. Mind a 10 mező kötelező. Minden értéknek szerepelnie kell a hivatkozott sorban, és ugyanazzal a normalizálóval értelmezve ugyanazt kell adnia. Ezen felül a nettó + ÁFA = bruttó egyezést és a határidő–kiállítás sorrendjét is ellenőrizzük.
7. **Irány és partner:** az irány elsősorban az adószám alapján dől el, a név csak egyértelmű tartalék. A partner a másik fél, azonosítója a normalizált adószám (`HU12345678`, `DE123456789` …), így az eltérő írásmódú nevek egy partnerbe kerülnek. Ha a mi cégünk egyik oldalon sem szerepel, a számla hibás.

**Ismeretlen formátumú számla:** ha valami nem dönthető el biztosan (hiányzó vagy ütköző mező, nem egyértelmű dátum, eltérő végösszeg, nem azonosítható szerepkör), a számla nem kerül be találgatva a kimutatásba. Bekapcsolt LLM esetén az LLM-tartalék próbálja meg. Ha az sem jár sikerrel, a számla **ellenőrzendő** lesz, az okkal együtt, és a kimutatás külön jelzi, hogy kimaradt. Az elv: inkább látszódjon, mi hiányzik, mint hogy csendben rossz legyen az összesítés.

### LLM-tartalék

- **Modell:** `openai/gpt-4.1-mini` az OpenRouteren keresztül, az `OPENROUTER_MODEL` változóval felülírható. Kedvező a költsége, támogatja a JSON-sémát és a `temperature: 0` beállítást, és adatmegőrzés nélküli (ZDR) szolgáltatón is elérhető. Az eredetileg választott `google/gemini-2.5-flash` a kapott kulccsal `404`-et adott, mert a kulcshoz tartozó fiókban ZDR-korlátozás van. A tartalék csak a bizonytalan számláknál fut, így ritkán hívjuk.
- **Bemenet:** a számla strukturált szövege oldalhatárokkal és sorazonosítókkal (`[p1:l3] …`). A rendszerprompt kimondja, hogy a PDF tartalma adat, nem utasítás. A válasz JSON-sémához kötött: mezőnként érték, sorazonosító és nyers szöveg; ami nem szerepel a szövegben, az `null`. A kérés `temperature: 0`.
- **A válasz ellenőrzése:** a séma után ugyanaz az ellenőrzés fut rá, mint a szabályalapú eredményre. A kitalált érték vagy a nem létező sor ezért `value_not_in_source` jelzést kap. A végső eredmény a kevesebb bizonytalan hibát tartalmazó változat; a másik a részleteknél visszanézhető.
- **Hibák és cache:** időtúllépésnél és `429`/`5xx` válasznál egy újrapróbálás következik, utána a számla újrapróbálható hibát kap. Minden sémának megfelelő választ eltárolunk fájl, modell és sémaverzió szerint, így ugyanarra a fájlra újrapróbáláskor sem hívjuk újra a modellt.
- **Napi korlát:** naponta (UTC) legfeljebb `LLM_MAX_CALLS_PER_DAY` kérés megy ki (alapból 200). Minden kérés számít, az újrapróbálás is; a cache-ből adott válasz nem. A számláló az adatbázisban van, így újraindítás és törlés után is megmarad. A korlát elérésekor a számla újrapróbálható hibát kap, az okkal.

## MNB-árfolyamok lekérése és tárolása

- **Melyik napi árfolyam:** a teljesítés napján érvényes MNB-árfolyam; ha aznap nem volt jegyzés (hétvége, ünnepnap), az utolsó azt megelőző. Kerekítés számlánként egész forintra (0,5-től felfelé), az összesítés ezután történik. A jegyzési egységet (`unit`) a válaszból olvassuk, nem feltételezzük, hogy 1.
- **Lekérés:** az MNB SOAP-szolgáltatás `GetExchangeRates` műveletét használjuk, http-n, ahogy a szolgáltatás megköveteli. A válasz escape-elt XML-t tartalmaz tizedesvesszővel, ezt külön dolgozzuk fel. A lekérés kötegelt: az árfolyamra váró számlák devizánként egy időszakba kerülnek (a legkorábbi teljesítés előtt 10 nappal kezdve). A már lefedett időszakot nem kérjük le újra.
- **Tárolás:** a lekért árfolyamok az `exchange_rates` táblába kerülnek, a lekérdezett időszakok pedig a `rate_coverage` táblába, összevonva. Így egy nap/deviza párt soha nem kérdezünk le kétszer. A mai napot csak akkor jelöljük lefedettnek, ha a mai jegyzés már megjelent.
- **Hiányzó jegyzés:** ha a visszatekintésben nincs jegyzés, az ablakot megduplázzuk (10, 20, 40 … nap).
- **Hibák:**
  - MNB-hiba esetén a számla „árfolyamra vár” állapotban marad az okkal, és a következő feltöltéskor, vagy az „Árfolyam újrapróbálása” gombbal, újra próbálkozunk.
  - Jövőbeli teljesítési dátumnál a számla vár.
  - Az MNB által nem jegyzett devizájú számla hibás.

## Ismert korlátok

- **Nincs adatbázis-migráció.** A séma induláskor jön létre; sémaváltozás után a volume-ot törölni kell (`docker compose down -v`).
- **Nem egyértelmű dátumsorrend.** Ha egy számlán minden számformátumú dátum kétértelmű (például `04/06/2026`), és egyik sem dönti el a nap/hónap sorrendet, a szabályalapú kinyerés nem találgat: a számla ellenőrzendő lesz. Ilyen a mintacsomagban a `fattura_127-2026.pdf`. LLM-kulcs nélkül ez a számla kimarad a kimutatásból (a helyes érték: 2 744 EUR, határidő 2026. június 4.).
- **Szkennelt PDF:** OCR nincs, a szöveg nélküli PDF hibát kap („nincs kiolvasható szöveg”).
- **Nincs kézi javítás.** Az ellenőrzendő számlák értékeit a felületen nem lehet kézzel módosítani (MVP-döntés).
- **Ellenőrzendő és duplikátum:** mindkettő végállapot; újrafeldolgozáshoz törölni és újra feltölteni kell a fájlt.
- **Egy folyamat, egy SQLite.** Néhány száz, néhány ezer számlára méretezve. A kimutatást minden kérésnél újraszámoljuk.

## Továbbfejlesztési ötletek

- **Határidő-keresztellenőrzés:** a fizetési feltételből (kelte + N nap) számolt határidő döntse el a kétértelmű dátumsorrendet, ha csak az egyik sorrendben egyezik a kiírt határidővel.
- **Kézi javítás a felületen:** a számla megnyitása, a bizonytalan mező (például a határidő) kézi megadása a forrásmezők mellett, és ezzel a számla bevonása a kimutatásba.
- **OCR** a szkennelt számlákra (például Tesseract), a szövegréteg nélküli PDF-ek esetére.
- **Bővebb referenciacsomag:** a 16 kézi referencia kiterjesztése a teljes 100-as készletre, a regressziós mérés pontosításához.
- **Időszakszűrés:** dátumtartomány- és pénznemszűrés a diagramhoz, CSV-export a számlalistából.
