## 1. Technológiai stack és architektúra meghatározása

A feladatleírást az OpenRouter API-kulcs eltávolítása után adtam át Claude-nak. Kódgenerálás előtt átbeszéltük a technológiai lehetőségeket az egyszerűség, a karbantarthatóság és a bővíthetőség szempontjából.

Backend oldalon elfogadtam a Python + FastAPI + SQLite kombinációt, mivel jól illeszkedik a feladathoz, és nem igényel összetett infrastruktúrát.

Claude kezdetben Jinja2-alapú frontendet javasolt, azonban a típusbiztonság, a komponensalapú felépítés és a későbbi bővíthetőség miatt a React + Vite + TypeScript mellett döntöttem.

Az architektúra kialakításánál a frontend és a backend elkülönítésére, a REST API-n keresztüli kommunikációra és az egyszerű Dockeres futtatásra törekedtem.

A további technológiai döntéseket a konkrét fejlesztési igények alapján, a következő szakaszokra hagytam, elkerülve a túltervezést.

## 2. Megvalósítási terv és referenciaadatok

A tervezéshez a Claude Code superpowers:brainstorming skilljét használtam a technológiai lehetőségek feltárására és a döntést igénylő kérdések rendszerezésére.

Kezdeti prompt:
```
Olvasd el a docs/FELADAT.md-t, és gyűjtsd össze a technológiai és módszertani döntéseket egy PLAN.md-ben, témák szerint, alternatívákkal és rövid, indokolt javaslatokkal. Részletes technikai tervet egyelőre ne készíts, először a döntéseket véglegesítsük.
```
Az első változatot két további prompttal finomítottam: kértem a szokatlan számlák (edge case-ek) kezelésének átgondolását és a felület kezdeti megtervezését.

Hogy legyen mivel ellenőrizni az adatkinyerést, 16 minta-számla adatait kézzel kigyűjtöttem egy JSON-fájlba (`backend/tests/data/expected_invoices.json`). A mintát úgy választottam, hogy a nehezebb esetek is benne legyenek: több pénznem, kétoldalas számla, hétvégi teljesítés. A szokatlan esetekre később saját minta-számlákat is készítek.

## 3. Technikai architektúra

A véglegesített döntések alapján Claude-dal elkészíttettem a technikai architektúrát (`ARCHITECTURE.md`), még az implementációs terv előtt.

Prompt:
```
A `docs/FELADAT.md` és a `PLAN.md` véglegesített döntései alapján készíts egy tömör, részletes technikai architektúrát `ARCHITECTURE.md` néven.

Tervezd meg a komponenseket, mappaszerkezetet, adatmodellt, adatáramlást, API-végpontokat, állapotkezelést és hibakezelést.

A lezárt döntéseket ne nyisd újra. Kerüld a túltervezést és a PLAN.md tartalmának ismétlését. Egyelőre ne térj át az implementációs tervre.
```
