# InvoiceFlow – fejlesztési szabályok

## Források (soha ne olvasd be egészben)

| Fájl | Mire |
|---|---|
| `docs/FELADAT.md` | Követelmények. Ami itt nincs, azt nem építjük. |
| `PLAN.md` | Lezárt döntések. |
| `ARCHITECTURE.md` | Komponensek, adatmodell, API, állapotok, hibakezelés. |
| `IMPLEMENTATION.md` | Implementációs terv, öt szakaszban, feladatonként. |

Ne olvasd be őket egészben. Előbb `grep -n "^#"` paranccsal keresd meg a címsort, és csak az érintett fejezetet olvasd be (`Read` `offset`/`limit` paraméterrel). Forrásfájlból is csak azt nyisd meg, amit a feladat érint.

## Munkamenet

- Implementáció csak a `/efficient-implementation <szakasz>` skill meghívásával indul, a `superpowers:executing-plans` skill szerint, közvetlen implementációval.
- Kizárólag a kijelölt szakaszon dolgozz. A szakasz végén futtasd le a „szakasz ellenőrzése” pontjait, majd állj meg.
- Az `IMPLEMENTATION.md`-ből csak a `Global Constraints` részt, az aktuális szakaszt és a felhasznált korábbi feladatok **Interfaces** blokkját töltsd be.
- Csak a ténylegesen teljesített lépést pipáld ki (`- [ ]` → `- [x]`), és csak akkor, ha az ellenőrzése lefutott.
- A lezárt döntéseket ne változtasd meg. Ha egy döntés nem tartható, állj meg, és írd le az okát.
- Csak azt építsd meg, amit a feladat vagy a terv kér. Saját ötletet legfeljebb egy mondatban javasolj.
- Ne delegálj automatikusan agentnek. Agent csak akkor indul, ha a felhasználó kéri.
- Ne commitolj, és ne hozz létre branchet vagy worktree-t. A commit-pontnál állj meg, és adj javasolt commitüzenetet.
- Az `AI_NAPLO.md`-t csak kérésre szerkeszd.

## Takarékosság

- Az RTK telepítve van. Ha a hookja nem aktív, a hosszú kimenetű parancsokat (git, pytest, ls, grep) `rtk` előtaggal futtasd; ha egy parancsot nem támogat, futtasd közvetlenül.
- Kerüld a felesleges eszközkimenetet (`-q`, `--tb=short`, `| tail -n 40`) és a magyarázatot. Állapotról legfeljebb egy sort írj, a szerkesztett fájlt ne olvasd vissza.
- A takarékosság nem mehet a helyesség és a tesztelés rovására. Tesztet, `ruff`-ot és `mypy`-t nem hagyhatsz ki. Hibás vagy váratlan kimenetet teljes terjedelmében nézz meg.

## Tesztelés

- Előbb a teszt, utána a kód. Egy feladat akkor kész, ha a tesztje, a `ruff` és a `mypy` is zöld.
- A tesztek nem indítanak valódi LLM- vagy MNB-hívást (`httpx.MockTransport`, hamis kliensek).
- Az előírt ellenőrzés kimenetét idézd. Sikert csak lefuttatott parancs után jelents.

## Adat és titkok

- Az `invoices/` mappa és a `backend/tests/data/expected_invoices.json` nem kerül a repóba. Az értékeik se kódba, se fixtúrába ne kerüljenek.
- Az `OPENROUTER_API_KEY` csak az alkalmazás futásidejű LLM-hívásaihoz való, fejlesztéshez és teszthez nem.
- Ne építs fájlnévre, kiállítóra vagy sablonra. Kiállítóhoz vagy számlaszámhoz kötött elágazás tilos.

## Kód

- Pénzösszeg mindig `Decimal`, `float` sehol. Forintösszeg `int`, `ROUND_HALF_UP`.
- Kód, azonosítók, kódkommentek: angol. Felület, hibaüzenetek, dokumentáció: magyar.
