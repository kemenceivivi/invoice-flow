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

## 8. A 2. szakasz végrehajtása

A 2. szakaszt (szabályalapú kinyerés, ellenőrzés, irány) teljes egészében lefuttattam a `/efficient-implementation 2` paranccsal. Mind a hét feladat elkészült, és a szakasz-ellenőrzés is lefutott. Az összes teszt átmegy (`pytest`: 135 teszt), a `ruff` és a `mypy` sem jelez hibát. A 16 kézi referenciaszámla mezőnként és irányban is egyezik.

Észrevétel: a `fattura_127-2026.pdf` határideje (`04/06/2026`) nem egyértelmű, mert a számlán egyik dátum sem dönti el a nap/hónap sorrendet. A helyes eredmény a május 5-i MNB EUR-árfolyammal számolt 2 744 euró, amelynek a júniusi kiadások között kell megjelennie. A sorrend a „Pagamento: 30 giorni data fattura” fizetési feltételből levezethető (május 5. + 30 nap = június 4.). Szabályként egyelőre nincs beépítve, így a számla most ellenőrzendő lesz, és kimarad a kimutatásból.

Az ilyen nem egyértelmű eseteket a jövőben a felületen jelezzük, az okkal együtt. A jövőben a felületen meg lehessen nyitni a számlát, és kézzel lehessen felvinni a helyes értéket, például a határidőt. Ez az MVP-n túli bővítés: a PLAN.md UI1 döntése szerint az MVP-ben nincs kézi javítás.

## 9. A 3. szakasz végrehajtása

A 3. szakaszt (MNB-árfolyam és aggregálás) teljes egészében lefuttattam a `/efficient-implementation 3` paranccsal. Mind a három feladat elkészült, és a szakasz-ellenőrzés is lefutott. Az összes teszt átmegy (`pytest`: 158 teszt), a `ruff` és a `mypy` sem jelez hibát.

Hozzáadott részek:
- MNB SOAP-kliens: napi árfolyamok lekérése, az egység (`unit`) kiolvasása, újrapróbálás hálózati hibánál; a tesztek rögzített MNB-választ használnak, valódi hívás nélkül.
- Árfolyam-kiválasztás a teljesítés napja szerint (hétvégén és munkaszüneti napon az előző jegyzés), a lekért időszakok nyilvántartása, átváltás egész forintra.
- Aggregálás: havi idősor a fizetési határidő szerint, üres hónapokkal; partnerenkénti összesítő bejövő és kimenő oszloppal.

A 16 referenciaszámlát a valódi MNB-árfolyammal is ellenőriztem: mind a 16 forintösszeg és árfolyam egyezik, a szombati teljesítéseknél a pénteki árfolyammal.

## 10. A 4. szakasz végrehajtása

A 4. szakaszt (tartós feldolgozás és API) teljes egészében lefuttattam a `/efficient-implementation 4` paranccsal. Elkészült az adatbázis, a háttérfeldolgozó, az FX-szakasz és a REST API. Mind a 211 teszt átmegy, a `ruff` és a `mypy` sem jelez hibát. A helyben futó backendre a 100 számla egy kérésben feltölthető: 99 `completed`, 1 `review` (`fattura_127-2026.pdf`), az ismételt feltöltés nem duplikál, és újraindítás után a megszakadt tételek újrapróbálhatók.

## 11. Az 5. szakasz végrehajtása

Az 5. szakaszt (felület, LLM-tartalék, Docker, README) a `/efficient-implementation 5` paranccsal futtattam le. Mind a 221 teszt átmegy, a `ruff`, a `mypy` és a frontend buildje is hibátlan.

Hozzáadott részek:
- LLM-tartalék: a bizonytalan számlák szövege sorazonosítókkal megy az OpenRouterre (`google/gemini-2.5-flash`), a válasz JSON-sémához kötött, és ugyanaz az ellenőrzés fut rá, mint a szabályalapú eredményre; a válaszokat eltároljuk, így ugyanarra a fájlra nem hívjuk újra a modellt.
- Felület: feltöltés több fájllal és húzással, kötegenkénti darabszámokkal; vonaldiagram a fizetési határidő szerint; partnertábla; szűrhető, rendezhető számlalista a mezők forrásával, PDF-linkkel, újrapróbálással és törléssel.
- README: indítás, architektúra, adatkinyerés, LLM, MNB-árfolyamok, ismert korlátok, továbbfejlesztési ötletek.

Dockerben a 100 számlából 99 kész és 1 ellenőrzendő, a 16 referencia forintösszege és árfolyama egyezik. A felület kézi bejárása az én feladatom maradt.

## 12. A felület átdolgozása

Az 5. szakaszban elkészült felületet nem találtam elég felhasználóbarátnak, ezért a GPT-Image segítségével terveket generáltattam. Kiválasztottam azt, amelyik a legjobban tetszett, és ez alapján készült el az új felület.

Két szempontra figyeltem:
- A felület legyen reszponzív.
- A fájlfeltöltés és a törlés gombja az oldal bármely pontján elérhető legyen.

## 13. Az LLM-modell cseréje

Az alapértelmezett modellt `google/gemini-2.5-flash`-ről `openai/gpt-4.1-mini`-re cseréltem. A Gemini a feladathoz kapott kulccsal `404`-es hibát adott, mert a kulcshoz tartozó OpenRouter-fiókban ZDR-korlátozás van (csak adatmegőrzés nélküli szolgáltató használható). Ez addig nem derült ki, mert a 100 számlát a szabályok LLM nélkül is megoldják.

Az új modellel egyszer, egy kitalált számlán kipróbáltam a tartalékot az alkalmazáson keresztül. A szabályok a „Bruttó végösszeg” címkét nem ismerték fel, az LLM igen: a számla kész lett.
