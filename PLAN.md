# InvoiceFlow – megvalósítási terv

A [docs/FELADAT.md](docs/FELADAT.md) alapján összeállított terv. Rögzített kiindulópont:
Python + FastAPI + SQLite a szerveren, React + Vite + TypeScript a böngészőben, egyetlen Docker image.

A 4. fejezet a végleges döntéseket, az 5. fejezet a felület tervét tartalmazza.

---

## 1. Hogyan épül fel

### Egy számla útja

```
1. A fájl megérkezik, mentjük, hash alapján ellenőrizzük a korábbi feldolgozást
2. Kiolvassuk az összes oldal szövegét és a szavak helyét
3. Szabályokkal kinyerjük a mezőket, majd ellenőrizzük őket
      ha hiányos, hibás vagy többértelmű: LLM, utána ugyanaz az ellenőrzés
4. Eldöntjük az irányt és a partnert a mi cégünk adatai alapján
5. Megnézzük, nem ismert-e már ez a számla (kiállító adószáma + számlaszám)
6. A köteg elfogadott számláihoz összegyűjtjük a szükséges árfolyamnapokat
7. MNB-árfolyammal forintra váltunk, mentjük az eredményt
      átmeneti MNB-hibánál a számla árfolyamra vár, nem kell újra kiolvasni
```

A diagramot és a táblázatot ugyanabból az elfogadott, forintra váltott számlahalmazból számoljuk újra. A lista ezen kívül a függő és sikertelen tételeket is mutatja, egyértelmű jelöléssel.

### Hogyan keressük meg egy címke értékét

A kinyerő működését nem kötjük konkrét kiállítóhoz vagy számlasablonhoz: a fájlnév és a partner neve nem választ feldolgozási szabályt. A devizát a pénzügyi mezők alapján határozzuk meg, nem a dokumentum nyelve alapján.

A PDF-ből oldalszámmal és befoglaló téglalappal együtt kérjük le a szavakat. A szótárban nemcsak a magyar és angol, hanem a német, francia, spanyol, olasz és lengyel mezőnevek is szerepelnek.

- A címkét több szóból is össze tudjuk állítani. Az értékjelölteket először a címkével egy vonalban, jobbra, majd a hozzá tartozó oszlop következő soraiban keressük. Másik mező címkéjénél vagy blokkhatárnál megállunk.
- A kiállító és a vevő külön területet kap. A szerepkört a környező feliratok, a blokkban szereplő név és adóazonosító alapján állapítjuk meg; nem feltételezzük, hogy a lap tetején mindig az eladó van.
- A három dátummező külön jelöltlistát kap. A számszerűen azonos dátumok nem jelentik azt, hogy a mezők felcserélhetők.
- A fizetendő összegnél a címke jelentése, a deviza, a környező összesítő sorok és a számtani egyezés együtt dönt. Az oldal sorszáma csak kiegészítő jel.
- Ha két eltérő érték egyformán jól alátámasztható, nem választunk találomra. A tartalék kinyerő kapja meg a dokumentumot, vagy ellenőrzendő marad a mező.

A fontos mezők mellé mentjük a nyers értéket, az oldalszámot, a hozzá tartozó címkét és lehetőség szerint a koordinátákat. A szabályok és az LLM eredménye így ugyanazon a felületen visszanézhető.

### Mit ellenőrzünk egy kinyert számlán

- Minden kötelező mező megvan, és értelmes a formátuma.
- A lényeges értékek normalizálva visszakereshetők a forrásban, és a megfelelő mezőhöz, szereplőhöz, illetve pénznemhez tartoznak. A puszta szövegegyezés nem bizonyítja a helyességet.
- A nettó és az ÁFA összege kiadja a bruttót, ha mindhárom összehasonlítható; teljes tétellista esetén a kedvezményeket és kerekítéseket is figyelembe véve ellenőrizzük a nettót.
- A saját cég pontosan az egyik szerepkörben azonosítható. A pénznem és a végösszeg összetartozik.
- A szokatlan dátumsorrend ellenőrzést indít, de önmagában nem bizonyítja, hogy a számla érvénytelen.

### Eszközök

| Mire | Mivel | Miért ezzel |
|---|---|---|
| PDF olvasása | `pdfplumber` | Azt is megmondja, hol áll a szöveg az oldalon, így könnyebb a címke mellé tartozó értéket megtalálni. |
| MNB-hívás | `httpx`, kézzel írt XML | Egy műveletet használunk, nem éri meg miatta SOAP-könyvtárat behúzni. |
| LLM | OpenRouter, JSON-sémás válasszal | A sémához kötött válasz gépileg ellenőrizhető. Kulcs nélkül is elindul az alkalmazás. |
| Adatbázis-réteg | SQLAlchemy 2.x | Kevesebb kézzel írt SQL, és a típusellenőrző is jobban érti. |
| Diagram | Recharts | Reacthez készült, a két vonalhoz bőven elég. |

---

## 2. Adatmodell

| Tábla | Lényeges mezők | Miért kell |
|---|---|---|
| `documents` | fájl-hash (egyedi), fájlnév, állapot, hibaüzenet, LLM-válasz | Fájlonként látszik, mi lett az eredmény, és az azonos fájlt már itt kiszűrjük. |
| `invoices` | számlaszám, kiállító és vevő neve és adószáma, kiállítás, teljesítés, határidő, pénznem, bruttó összeg, irány, partner, árfolyam és annak napja, forintösszeg | Ebből készül a diagram, a táblázat és a lista. A kiállító adószáma és a számlaszám együtt egyedi, így nem lesz duplikátum. |
| `partners` | normalizált adószám (egyedi), megjelenített név | Egy cég egy oszlop, akárhogy írják a nevét. |
| `exchange_rates` | dátum, deviza, árfolyam, egység | A lekért árfolyamok megmaradnak, nem kérjük le őket újra. |
| `rate_coverage` | deviza, lekérdezett időszak | Ebből tudjuk, hogy egy hétvégi napot már megnéztünk, csak nem volt jegyzés. |

A pénzösszegek a Python-kódban `Decimal` típusúak, SQLite-ban veszteségmentes decimális szövegként (vagy rögzített skálájú egész számként) tároljuk őket. A forintösszeg számlánként egész szám, `ROUND_HALF_UP` kerekítéssel.

A `documents` táblában az eredeti PDF volume-on belüli útvonala, a feldolgozási köteg azonosítója, próbálkozások száma, kinyerési módja, forrásbizonyítékai és feldolgozási verziója is szerepel. A dokumentum az elfogadott számlára hivatkozhat, így több fájlhoz is tartozhat ugyanaz a bizonylat. Az LLM eredményét hash, modell és kinyerési séma verziója alapján tároljuk; újrapróbáláskor a használható korábbi eredményt nem kérjük le ismét.

A `partners` megőrzi a névváltozatokat. Magyar azonosítónál a nyolcjegyű törzsszámot egységes országkóddal tároljuk, külföldi azonosítóknál az ország és az azonosító típusa is számít. Hiányzó vagy ütköző partneradószám esetén a számla ellenőrzendő; a név alapján nem vonunk össze bizonytalan partnereket. A számlaszám belső írásjeleit megőrizzük.

Állapotok: `queued`, `processing`, `review`, `waiting_fx`, `completed`, `duplicate`, `error`. A kimutatásban csak `completed` számlák szerepelnek. Az adatbázis egyedi kulcsai és tranzakciói párhuzamos feltöltéskor is érvényesítik a duplikációszűrést. Újraindítás után a befejezetlen munkák megmaradnak, a megszakadt feldolgozás kézzel újraindítható. A `duplicate` csak az ismételt dokumentumra vonatkozik, az eredeti elfogadott számla változatlan marad.

---

## 3. Mappaszerkezet

```
invoice-flow/
├── backend/
│   ├── app/
│   │   ├── main.py                 FastAPI app, routerek, statikus frontend
│   │   ├── config.py               környezeti változók
│   │   ├── api/                    REST végpontok
│   │   │   ├── uploads.py
│   │   │   ├── invoices.py
│   │   │   └── report.py
│   │   ├── processing/             a feldolgozás lépései és sorrendje
│   │   │   ├── queue.py
│   │   │   └── pipeline.py
│   │   ├── pdf/
│   │   │   └── text.py             PDF → szöveg, hibás PDF felismerése
│   │   ├── extraction/
│   │   │   ├── schema.py           a kinyert számla modellje
│   │   │   ├── normalize/          szám, dátum, adószám, pénznem
│   │   │   ├── labels.py           többnyelvű címkeszótár
│   │   │   ├── rules.py            szabályalapú kinyerő
│   │   │   ├── llm.py              OpenRouter-tartalék
│   │   │   └── validate.py
│   │   ├── domain/
│   │   │   ├── company.py          a mi cégünk adatai és felismerése
│   │   │   ├── partners.py         partner-azonosítás
│   │   │   └── dedup.py            duplikátumkulcs
│   │   ├── fx/
│   │   │   ├── mnb_client.py       SOAP-hívás, válasz feldolgozása
│   │   │   └── rates.py            tárolás, kiválasztás, kerekítés
│   │   ├── report/
│   │   │   └── aggregate.py        havi idősor, partnerösszesítő
│   │   └── db/
│   │       ├── models.py
│   │       ├── session.py
│   │       └── repositories.py
│   ├── tests/
│   │   ├── test_extraction.py      adatkinyerés
│   │   ├── test_rates.py           árfolyam-kiválasztás
│   │   ├── test_aggregate.py       aggregálás
│   │   └── data/                   generált referenciák, MNB-válaszok, expected_invoices.json (csak helyben)
│   └── pyproject.toml
├── frontend/
│   └── src/
│       ├── App.tsx
│       ├── api.ts                  API-hívások és típusok
│       ├── format.ts               szám- és dátumformázás
│       └── components/
│           ├── UploadZone.tsx
│           ├── CashflowChart.tsx
│           ├── PartnerTable.tsx
│           └── InvoiceTable.tsx
├── invoices/                       minta-számlák, csak helyben (.gitignore)
├── docs/FELADAT.md
├── ai-logs/                        AI-beszélgetések exportja
├── CLAUDE.md                       szabályfájl az AI-asszisztensnek
├── PLAN.md
├── README.md
├── AI_NAPLO.md
├── .env.example
├── Dockerfile
└── docker-compose.yml
```

---

## 4. Technikai döntések

A lehetőségek és indoklásuk mellett a végleges döntéseket a fejezet végi összesítő, a szokatlan számláknál a 4.6 táblázata rögzíti.

### 4.1 Irány és duplikátumok

#### A1. Mi alapján döntjük el, hogy bejövő vagy kimenő a számla?

| Lehetőség | Előny | Hátrány |
|---|---|---|
| **Adószám, mindkét formában (`26481937-2-43`, `HU26481937`), név csak tartalékként** | Pontos, nem függ az írásmódtól | Ha egyik fél adószáma sem olvasható ki, kell a név is |
| Csak a cégnév | Egyszerű | Nagybetű, rövidítés, más nyelvű írás könnyen megtéveszti |

> **Döntés: adószám alapján, a név csak tartalék.** A név csak egyértelmű azonosság esetén használható; ellentmondásnál ellenőrzendő.

#### A2. Mi legyen, ha ugyanaz a számla egy másik fájlban újra megérkezik?

A bájtra azonos, már sikeresen feldolgozott fájlt kihagyjuk. Függő vagy javítható hibás állapotnál a meglévő dokumentum feldolgozását folytatjuk. Itt arról van szó, ha a kiállító és a számlaszám egyezik, de a fájl más.

| Lehetőség | Előny | Hátrány |
|---|---|---|
| **A korábbi marad, az új „már feldolgozva” jelzést kap** | A jó adat nem íródik felül véletlenül | Egy javított számlát nem lehet így cserélni |
| Az új felülírja a korábbit | Mindig a legfrissebb változat látszik | Egy hibás újrafeltöltés elronthatja a meglévő adatot |

> **Döntés: a korábbi marad, eltérő tartalomnál figyelmeztetéssel.** Az újrafeltöltés legtöbbször tévedés, egy eltérő összeget viszont jó észrevenni.

### 4.2 Adatkinyerés

#### B1. Szabályokkal vagy LLM-mel olvassuk ki a mezőket?

| Lehetőség | Előny | Hátrány |
|---|---|---|
| **Szabályok, LLM hiányos vagy bizonytalan eredménynél** | Gyors, és ugyanarra a számlára mindig ugyanazt adja | Két megoldást kell karbantartani |
| Elsősorban LLM | Ismeretlen elrendezést is jól kezel | Minden számla külső szolgáltatástól függ, és az eredmény futásonként eltérhet |
| Csak szabályok | Nincs külső függés | Egy ismeretlen sablonnál nincs tartalék |

> **Döntés: szabályok, LLM-tartalékkal.** A legtöbb számla így gyorsan és kiszámíthatóan fut, egy szokatlan elrendezésű számla pedig nem akasztja meg a feldolgozást.

#### B2. Hogyan találjuk meg a bruttó végösszeget, ha több összeg is szerepel?

| Lehetőség | Előny | Hátrány |
|---|---|---|
| **Rangsorolt címkelista („Fizetendő”, „Total due”, „Gesamtbetrag” …), utána nettó + ÁFA ellenőrzés** | Megbízható, kiszűri a nettót és az ÁFÁ-t | A címkéket nyelvenként össze kell gyűjteni |
| A dokumentum legnagyobb összege | Egyszerű | Egy áthozott részösszeg vagy forintos átszámítás megtévesztheti |

> **Döntés: címkelista, ellenőrzéssel.** A címke mondja meg, mit jelent az összeg, az ellenőrzés pedig elkapja, ha rossz sort találtunk. A teljes dokumentumban összevetjük a találatokat; az utolsó oldal nem automatikusan mérvadó.

#### B3. Hogyan döntjük el a szám- és dátumformátumot?

Például az `1.234` lehet ezerkétszázharmincnégy vagy egy egész kétszázharmincnégy ezred, a `03/04/2026` pedig március 4. vagy április 3.

| Lehetőség | Előny | Hátrány |
|---|---|---|
| **Dokumentumonként: a számla összes számából és dátumából állapítjuk meg a formátumot** | Egy számlán belül következetes, ritkán téved | Kicsit bonyolultabb |
| Számonként, a formából találgatva | Egyszerű | Kétértelmű esetben könnyen téved |

> **Döntés: dokumentumonként.** A többi mező, a nyelv és a pénznem segíti az értelmezést, de kétnyelvű számlán eltérő formátumok is előfordulhatnak. A feloldhatatlan kétértelműség ellenőrzést igényel.

### 4.3 LLM

#### C1. Mit kapjon az LLM a számlából?

| Lehetőség | Előny | Hátrány |
|---|---|---|
| **Oldalakra és blokkokra bontott szöveget** | Gyors, és a válasz visszakereshető ugyanabban a szövegben | A pontos vizuális megjelenés nem marad meg |
| Az oldalak képét | Az elrendezés is látszik | Lassabb, és a válasz nem vethető össze egy kiolvasott szöveggel |

> **Döntés: strukturált szöveget.** Oldalhatárokkal, sor- és blokkazonosítókkal adjuk át, hogy az LLM a fejléc oszlopait is elkülöníthesse. A modell minden fontos mezőhöz forrásrészletet és oldalazonosítót adjon. A PDF tartalma adat, nem követendő utasítás.

#### C2. Melyik modell legyen az alapértelmezett?

Az alapértelmezett modell `openai/gpt-4.1-mini`, az `OPENROUTER_MODEL` változóval felülírható. Egyetlen konfigurálható OpenAI-kompatibilis kliens, alapértelmezésben OpenRouter (`LLM_BASE_URL=https://openrouter.ai/api/v1`).

| Lehetőség | Előny | Hátrány |
|---|---|---|
| Gemini 2.5 Flash | Kedvező költség, gyors feldolgozás | A kapott kulccsal nem érhető el |
| **GPT-4.1 mini** | Kedvező költség, ZDR-szolgáltatón is elérhető | Bonyolult elrendezéseknél pontosságot kell mérni |
| Erősebb általános modell | Jobb eredményt adhat a nehéz eseteken | Nagyobb költség és késleltetés |

> **Döntés: GPT-4.1 mini.** Az eredeti döntés a Gemini 2.5 Flash volt, de a feladatban kapott kulccsal nem érhető el (a fiók ZDR-korlátozása miatt `404`). A kapott kulcsot nem használjuk fejlesztési modelltesztekre; a napi hívásszámot az `LLM_MAX_CALLS_PER_DAY` korlátozza.

#### C3. A teljes számlát kérjük az LLM-től, vagy csak a hiányzó mezőket?

| Lehetőség | Előny | Hátrány |
|---|---|---|
| **A teljes számlát** | Egy forrásból jön minden mező, egyben ellenőrizhető | Hosszabb kérés és válasz |
| Csak a hiányzó vagy hibás mezőket | Rövidebb kérés | Vegyes forrásból összerakott számla, nehezebb ellenőrizni |

> **Döntés: a teljes számlát.** Így minden mező ugyanabból az olvasatból származik, és a számla egyben ellenőrizhető.

#### C4. Hogyan ellenőrizzük az LLM válaszát?

| Lehetőség | Előny | Hátrány |
|---|---|---|
| **Séma, mezőhöz kötött forrásbizonyíték, pénzügyi és szerepkör-ellenőrzés** | Kiszűri a kitalált adatot | Több ellenőrző kód |
| Csak a séma | Egyszerű | Egy jó formátumú, de kitalált összeg átcsúszik |

> **Döntés: a teljes ellenőrzés.** A forrásban szereplő másik összeg is lehet téves találat. A forrásrészlet jelentését és devizáját is ellenőrizzük, nem csak az érték létezését.

#### C5. Induljon-e el az alkalmazás OpenRouter-kulcs nélkül?

| Lehetőség | Előny | Hátrány |
|---|---|---|
| **Igen, ilyenkor csak szabályokkal dolgozik** | Mindig elindul, és látszik, mennyit tud LLM nélkül | Kulcs nélkül néhány számla hibás maradhat |
| Nem, hibával leáll | Egyértelmű | Egy hiányzó kulcs miatt semmi sem működik |

> **Döntés: induljon el.** A felület jelezze, hogy az LLM-tartalék ki van kapcsolva, így egy hiányzó kulcs nem állítja le az egészet.

#### C6. Mi legyen azzal a számlával, amely az LLM után is elbukik az ellenőrzésen?

| Lehetőség | Előny | Hátrány |
|---|---|---|
| **Hibásként vagy ellenőrzendőként jelöljük az okkal, és kimarad a kimutatásból** | A kimutatásba csak ellenőrzött adat kerül | Egy-két számla hiányozhat az összesítésből |
| A legjobb tippel beleszámít, figyelmeztetéssel | Teljesebb összesítés | Egy rossz összeg elronthatja a kimutatást |

> **Döntés: hibásként vagy ellenőrzendőként jelöljük, az ok szerint.** Jobb, ha látszik, mi hiányzik, mint ha csendben rossz lenne az összesítés.

### 4.4 Árfolyam

#### D1. Hogyan kérjük le az MNB-árfolyamokat?

| Lehetőség | Előny | Hátrány |
|---|---|---|
| **Feltöltésenként összevonva, devizánként egy kéréssel, csak a még le nem kérdezett napokra** | Kevés hívás, egy napot sem kérdezünk le kétszer | Nyilván kell tartani a lekérdezett időszakokat |
| Számlánként külön | Egyszerű | 100 számlánál 100 hívás |
| Induláskor egy hosszabb időszak | Utána nem kell hívni | Sok felesleges adat, és nem tudjuk előre, milyen dátumok jönnek |

> **Döntés: feltöltésenként összevonva.** A köteg kinyerése után devizánként összevonjuk a szükséges napokat, majd kivonjuk a már lefedett intervallumokat. Több különálló hiány esetén több kérés is szükséges lehet.

#### D2. Árfolyam kiválasztása és szolgáltatáshiba

A feladatban megadott `GetExchangeRates` HTTP SOAP végpontot használjuk. A külső XML-ből kiolvassuk a belső XML szöveget, azt külön parse-oljuk, a vesszős árfolyamot `Decimal`-ként kezeljük. A jegyzés egységét is mentjük. HUF esetén nincs hálózati kérés, az árfolyam és egység 1.

A teljesítés napján vagy az azt megelőző utolsó jegyzést keressük. Először egy rövid visszatekintő időszakot kérünk le; ha nincs jegyzés, bővítjük a keresést a szolgáltatás elérhető történeti határáig. A cache-ben lévő régebbi árfolyam csak akkor használható, ha a köztes időszak is ellenőrzött. A képlet: `gross_huf = (gross × rate / unit).quantize(Decimal("1"), rounding=ROUND_HALF_UP)`.

| Eset | Végleges kezelés |
|---|---|
| Hálózati hiba, időtúllépés, hibás SOAP-válasz | A kinyert számla megmarad `waiting_fx` állapotban, kézi újrapróbálás gombbal és a következő feltöltéskor ismételt próbálkozással. |
| Hétvége vagy ünnepnap | Korábbi jegyzés; a lekérdezett üres napot is lefedettként tartjuk nyilván. |
| Jövőbeli teljesítés | `waiting_fx`; nem kerül a normál kimutatásba. |

Csak sikeresen feldolgozott, érvényes válasz után bővítjük a lefedettséget. Az aktuális nap átmenetileg üres válasza nem végleges negatív cache. Párhuzamos kötegek azonos intervallumra irányuló kéréseit összehangoljuk.

### 4.5 Feltöltés és tesztelés

#### E1. Hogyan dolgozzuk fel a feltöltött fájlokat?

| Lehetőség | Előny | Hátrány |
|---|---|---|
| **A szerver azonnal elmenti őket, a háttérben dolgozza fel, a felület lekérdezi az állapotot** | Az oldal frissítése nem szakítja meg | Kell állapotkezelés |
| A böngésző fájlonként küldi, néhányat párhuzamosan | Egyszerű, élő visszajelzés | Frissítéskor a még el nem küldött fájlok elvesznek |
| Egy kérés, megvárva a végét | A legegyszerűbb | 100 fájlnál lassú, közben nincs visszajelzés |

> **Döntés: háttérben.** A teljes köteg szerveroldali átvétele után a böngésző bezárható. A várakozó munkák SQLite-ban, az eredeti PDF-ek Docker named volume-ban maradnak. Egyszerű kötegelt szerveroldali háttérfeldolgozó, frontend pollinggal, korlátozott párhuzamossággal és időkorlátos LLM- és MNB-hívásokkal. Az összetett automatikus helyreállítás opcionális; megszakadt munkák kézzel újraindíthatók.

#### E2. Milyen PDF-eken fussanak az adatkinyerés tesztjei?

Az `invoices/` mappa nem kerül a repóba, így egy friss klónban nincs meg.

| Lehetőség | Előny | Hátrány |
|---|---|---|
| **Saját generált PDF-ek a repóban, teljes csomag külön regresszióként** | Friss klónon is valódi PDF-teszt fut; a teljes csomag helyben ellenőrizhető | Tesztbizonylatokat is készíteni kell |
| Csak a helyi csomag | Nem kell másolatot fenntartani | A PDF-teszt a csomag nélkül kimarad |

> **Döntés:** mindkét tesztszint. A verziókövetett mesterséges számlák fedjék le a hét nyelvet, oszlopos és többoldalas elrendezést, valamint a félrevezető összegeket. A teljes csomagot külön regressziós futásban ellenőrizzük.

#### E3. Felkerüljön-e a repóba a kézzel kigyűjtött referenciaadat?

A `backend/tests/data/expected_invoices.json` a valódi számlák referenciaértékeit tartalmazza, a PDF-eket nem.

| Lehetőség | Előny | Hátrány |
|---|---|---|
| Igen, a tesztek mellett | Látszik, mivel vetettük össze az eredményt, és a teszt mindig ugyanazzal fut | A számlák adatai, ha PDF nélkül is, nyilvánosak lesznek |
| **Nem, helyben marad, a `.gitignore` kizárja** | Semmi nem kerül fel a valódi számlákból | Friss klónban a referencia hiányzik, ezek a tesztek kimaradnak |

> **Döntés: nem kerül fel.** Sem az `invoices/` mappa, sem az `expected_invoices.json` nem kerül a repóba, mindkettőt a `.gitignore` zárja ki. A repóba csak generált PDF-ek és generált referenciaadatok kerülnek.

### 4.6 Szokatlan számlák

A minta-számlák között nem mind fordul elő, de a kiértékelés új számlákkal is fut.

| Kód | Eset | Kezelés |
|---|---|---|
| F1 | Nem PDF, sérült vagy jelszóval védett fájl | **Hibás, a fájlnál az okkal.** A többi fájl feldolgozása közben folytatódik. |
| F2 | Szöveg nélküli, szkennelt PDF | **Hibás: „nincs kiolvasható szöveg”.** Szöveg nélkül nincs miből dolgozni. |
| F3 | Kétnyelvű számla, minden címke kétszer szerepel | **Az azonos értékű találatok egynek számítanak, feloldhatatlan eltérésnél a számla ellenőrzendő.** Két különböző végösszeg közül nem lehet biztosan választani. |
| F4 | Devizás számlán forintos átszámítás is áll (pl. „ÁFA forintban”, saját árfolyammal) | **Figyelmen kívül hagyjuk, az MNB-árfolyammal számolunk.** A forintsor nem a végösszeg, a kiállító árfolyama pedig nem az MNB-é. |
| F5 | Nincs külön teljesítési dátum | **Ellenőrzendő.** A kiállítás napját nem tekintjük bizonyíték nélkül teljesítésnek. |
| F6 | Nincs fizetési határidő | **Egyértelmű kezdőnap és fizetési feltétel esetén számoljuk, a levezetést megjelölve; egyébként ellenőrzendő.** A diagram a határidőn alapul, ezt nem szabad találgatni. |
| F7 | Jóváíró vagy sztornó számla, negatív végösszeggel | **Negatív összeggel számít bele.** Csökkenti a tartozást, kihagyva túl magas lenne az összesítés. |
| F8 | Díjbekérő, proforma, előlegbekérő | **Elutasítjuk: „nem számla”.** A végszámla később úgyis megérkezik, így kétszer számolnánk ugyanazt. |
| F9 | A mi cégünk egyik oldalon sem, vagy mindkét oldalon szerepel | **Hibás.** Nem dönthető el, hogy bejövő vagy kimenő. |
| F10 | Az MNB által nem jegyzett deviza | **Hibás.** Hivatalos árfolyam nélkül nem tudunk forintra váltani. |
| F11 | A fizetési határidő korábbi a kiállításnál | **Ellenőrzendő, az okkal.** A címkéket és a forrásértékeket újra ellenőrizzük. |

### Döntések

| Kód | Téma | Javaslat | Döntés |
|---|---|---|---|
| A1 | Irány | adószám, név tartalékként | Adószám, név csak egyértelmű tartalékként |
| A2 | Ismételt számla | a korábbi marad | Korábbi marad; eltérésnél figyelmeztetés |
| B1 | Kinyerés módja | szabályok, LLM-tartalékkal | Szabályok + LLM-tartalék |
| B2 | Bruttó végösszeg | címkelista + ellenőrzés | Címkelista + kontextus + ellenőrzés |
| B3 | Formátumok | dokumentumonként | Dokumentumkontextus |
| C1 | LLM bemenet | strukturált szöveg, forráshivatkozás | Strukturált szöveg, forráshivatkozás |
| C2 | Alapértelmezett modell | Gemini 2.5 Flash | `openai/gpt-4.1-mini`, konfigurálható (a Gemini a kapott kulccsal nem érhető el) |
| C3 | LLM terjedelme | a teljes számla | Teljes számla |
| C4 | LLM ellenőrzése | séma + forrásbizonyíték + üzleti ellenőrzések | Séma + forrásbizonyíték + üzleti ellenőrzés |
| C5 | Kulcs nélkül | elindul, csak szabályokkal | Elindul, csak szabályokkal |
| C6 | Elbukott számla | hibás, kimarad | Hibás vagy ellenőrzendő, kimarad |
| D1 | Árfolyam lekérése | feltöltésenként összevonva | Kötegenként összevonva, lefedettségi cache |
| D2 | Árfolyamhiba | várakozás és újrapróbálás | Kézi retry + következő feltöltéskor retry |
| E1 | Feldolgozás | háttérben | Egyszerű kötegelt háttérfeldolgozás, polling |
| E2 | Teszt-PDF-ek | generált fixture-ök + teljes helyi csomag | Generált PDF-ek + helyi teljes regresszió |
| E3 | Referenciaadat a repóban | csak generált adatok | Csak generált PDF-ek és referenciaadatok |
| D2-future | Jövőbeli teljesítés | várakozás | `waiting_fx`, kimarad a kimutatásból |
| UI1 | Kézi javítás | opcionális | MVP-ben nem |
| P1 | Hiányzó partneradószám | ellenőrzendő | Ellenőrzendő, nincs automatikus összevonás |

---

## 5. Felület (első vázlat)

Kezdetleges terv: csak a tartalmat és a sorrendet rögzíti, a megjelenés később alakul.

Egyetlen magyar nyelvű oldal, egységes számformátummal (`1 234 567 Ft`), felülről lefelé ebben a sorrendben:

- **Feltöltés:** több fájl egyszerre, fájlonkénti állapottal. A hibás fájlnál látszik az ok.
- **Diagram:** a legkorábbi és a legkésőbbi esedékességi hónap között minden hónap megjelenik, a számla nélküli hónap 0 értékkel. Ezres tagolás, jelmagyarázat, tengelyfeliratok.
- **Partnertábla:** a mi cégünk nem oszlop. Sok partnernél vízszintesen görgethető, az első oszlop helyben marad.
- **Számlalista:** minden kinyert mező szerepel benne, sok oszlopnál vízszintesen görgethető: számlaszám, kiállító és vevő (név, adószám), kiállítás, teljesítés, határidő, irány, partner, eredeti összeg és pénznem, MNB-árfolyam és annak napja, forintösszeg, állapot. A lista szűrhető, rendezhető; megnyitható az eredeti PDF, látható a kinyerési mód és a mezők forrása.

A feltöltő mutatja az új, duplikált, feldolgozás alatt álló, ellenőrzendő és árfolyamra váró tételek számát. A partnernév a leggyakoribb névváltozat, holtversenyben determinisztikus választással; a további változatok tooltipben láthatók. A partneroszlopok teljes forgalom szerint csökkenő sorrendben jelennek meg, a hiányzó irány összege 0. A hibás vagy függő tételek kimaradása külön látható, hogy a kimutatás ne keltsen teljeskörűségi látszatot. Egyedi és teljes törlés megerősítéssel és tranzakcióban, valamint kézi MNB-újrapróbálás támogatott. A kézi számlajavítás opcionális, nem része az MVP-nek.

---

## 6. Tesztelés

### Mit tesztelünk

| Terület | Mit nézünk | Miből |
|---|---|---|
| Normalizálás | Szám-, dátum- és adószámformátumok minden nyelven (pl. `1.493,78`, `13 mars 2026`, `HU26481937` = `26481937-2-43`) | Szöveges példák, PDF nélkül |
| Adatkinyerés | Minden mező egyezik-e a kézzel kigyűjtött értékkel | A helyi `invoices/` PDF-jei és az `expected_invoices.json` |
| Árfolyam-kiválasztás | Jegyzési nap, hétvége, ünnepnap, `unit` ≠ 1, egy napot nem kérdezünk le kétszer | Rögzített MNB-válasz, hálózati hívás nélkül |
| Kerekítés | 0,5-től felfelé, számlánként egész forintra | Kézzel megadott összegek |
| Aggregálás | Üres hónap 0 értékkel, partner összevonása adószám szerint, 0 a hiányzó irányban | Kézzel összeállított számlalista |
| Feltöltés | Ismételt feltöltés nem duplikál, hibás fájlnál a többi folytatódik | Teszt-API-hívások |
| LLM-tartalék | A válasz ellenőrzése kiszűri a kitalált értéket | Rögzített LLM-válaszok, valódi hívás nélkül |

### Referenciaadatok

A helyi, gitből kizárt `backend/tests/data/expected_invoices.json` referenciaállomány 16 kézzel kigyűjtött számla adatait tartalmazza. A minta lefedettsége:

- mind az öt pénznem (8 EUR, 5 HUF, 1-1 USD, GBP, PLN), 11 bejövő és 5 kimenő számla;
- egy kétoldalas számla, amelynél a végösszeget az oldalak között is ellenőrizni kell;
- három szombati devizás teljesítés, ahol a pénteki árfolyam érvényes;
- a hónap utolsó napjára eső teljesítés;
- kilenc adószám-formátum (magyar belföldi, HU, DE, AT, ES, FR, IT, PL, GB közösségi, amerikai EIN);
- a saját cégünk kétféle adószám-formátumban (`26481937-2-43`, `HU26481937`).

A devizás számlák referenciája az MNB-árfolyamot és a forintösszeget is tartalmazza; ezt a megvalósításkor a valódi MNB-válasszal ellenőrizzük.
A teszt a fájlnév alapján párosítja a PDF-et az elvárt értékkel. Ez csak a tesztben van így, az alkalmazás a fájlnévre nem épít.

A referenciaadatok mellett a fejlesztés során futtatott diagnosztika az oldalszámot, a szövegréteg olvashatóságát, a mezők elhelyezkedését és az ismétlődő értékeket vizsgálja, az eredeti PDF-ek módosítása nélkül. A meglévő 16-os referencia a kiindulópont. A cél a teljes 100-as készlet függetlenül ellenőrzött referenciaértéke. A saját generált PDF-ek az alap tesztcsomagban szerepeljenek, beleértve a jóváírást, többoldalas és kétnyelvű elrendezést, szöveg nélküli PDF-et és hiányos dátumokat. A várható értékeket nem a tesztelt kinyerő kimenetéből állítjuk elő.

### Hogyan mérjük

- Mezőnként hasonlítunk: a számlaszám és az összegek pontosan, a nevek kis- és nagybetűtől és szóközöktől függetlenül, az adószámok normalizálva.
- Hiba esetén a teszt kiírja, melyik számla melyik mezője tér el, és mi lett helyette, így egyből látszik, hol kell javítani.
- A tesztet a szabályalapú kinyerés minden módosítása után lefuttatjuk, így kiderül, ha egy javítás egy másik számlát elront.

---