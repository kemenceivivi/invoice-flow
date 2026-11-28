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

A lezárt döntéseket ne nyisd újra. Kerüld a túltervezést és a PLAN.md tartalmának ismétlését.
```

## 4. Implementációs terv

Az implementációs tervet (`IMPLEMENTATION.md`) Claude a `superpowers:writing-plans` skill-lel készítette el. Feladatonként rögzíti az érintett fájlokat, az interfészeket, a teszteket és a commit-pontokat, hogy a végrehajtás során ne kelljen újra dönteni.

## 5. Szakaszokra bontás és végrehajtás

Már a terv elkészítésekor kértem, hogy a megvalósítás ne egyetlen prompttal történjen, hanem öt, külön tesztelhető szakaszban:
```
Nem szeretném az egész feladatot egy prompttal megvalósítani. Kb. 5 részben legyen meg, de minden rész legyen valamilyen módon tesztelhető.
```
A terv így 25 feladatot tartalmaz öt szakaszba rendezve: alapok, adatkinyerés, árfolyam és aggregálás, feldolgozás és API, felület és Docker. Az adatkinyerés került előre, mert az a legkockázatosabb rész, így korán mérhető a kézi referenciaadatokon.

A skill agentes végrehajtást (`superpowers:subagent-driven-development`) ajánlott. Ezt elvetettem, mert sok tokent használ, és a feladatokat úgyis átnézem. Helyette a `superpowers:executing-plans` skillt választottam, amellyel a Claude Code ugyanabban a munkamenetben, közvetlenül hajtja végre a tervet.

## 6. Szabályfájl, saját skill és RTK

A `CLAUDE.md` szabályfájlt és az `efficient-implementation` skillt azért hoztam létre, hogy az AI a terv szerint, szakaszonként haladjon, és takarékosan bánjon a kontextussal.

Prompt (rövidítve):
```
Készíts egy tömör CLAUDE.md fájlt a projekt fejlesztési szabályaihoz, valamint egy efficient-implementation skillt. A fejlesztés szakaszonként, a superpowers:executing-plans skill-lel történjen, csak a szükséges dokumentumrészeket töltsd be, ne delegálj agenteknek, a commit-pontoknál állj meg, a commitot én végzem.
```

A `CLAUDE.md` a forrásdokumentumok szerepét, a munkamenetet, a takarékossági és tesztelési szabályokat, valamint az adatokra és titkokra vonatkozó tiltásokat tartalmazza. A fejlesztői parancsokat kivettem belőle, mert a tervben már szerepelnek.

A skillt a `/efficient-implementation <szakasz>` paranccsal indítom. Csak az adott szakaszt tölti be, kipipálja a teljesített lépéseket, a commit-pontoknál és a szakasz végén megáll. Magától nem indulhat el, így nem kezd bele véletlenül az implementációba.

A parancsok kimenetének tömörítésére feltelepítettem az RTK-t. Egy `git status` és `git log` futtatásán 57%-os tokenmegtakarítást mért.

## 7. Az 1. szakasz végrehajtása

Az 1. szakaszt (konfiguráció, normalizálás, PDF-olvasás) teljes egészében lefuttattam a `/efficient-implementation 1` paranccsal. Mind a négy feladat elkészült a szakaszon belül, és a szakasz-ellenőrzés is lefutott. Az összes teszt átmegy (`pytest`: 70 teszt), a `ruff` és a `mypy` sem jelez hibát.
