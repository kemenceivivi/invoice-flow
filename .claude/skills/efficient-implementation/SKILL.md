---
name: efficient-implementation
description: Az IMPLEMENTATION.md egy szakaszának végrehajtása közvetlen implementációval, takarékos kontextussal, commit-pontoknál megállva. Csak a felhasználó explicit meghívására.
argument-hint: "<szakasz száma: 1–5>"
disable-model-invocation: true
---

# Hatékony implementáció – egy szakasz

A végrehajtandó szakasz: `$ARGUMENTS`. Ha ez nem 1 és 5 közötti szám, kérdezz rá, és ne kezdj bele.

A CLAUDE.md szabályai érvényesek. Ez a skill csak a munkamenetet adja hozzá.

## 1. Indulás

1. Töltsd be a `superpowers:executing-plans` skillt, és kövesd, ezekkel az eltérésekkel:
   - te implementálsz, közvetlenül; agentet nem indítasz;
   - nem hozol létre branchet vagy worktree-t, és nem commitolsz;
   - a `superpowers:finishing-a-development-branch` lépést kihagyod;
   - a terv „Commit-pont” lépésénél megállsz (lásd 4. pont).
2. A szerkezetet a `grep -n "^## \|^### " IMPLEMENTATION.md` paranccsal térképezd fel.
3. Csak ezeket olvasd be az `IMPLEMENTATION.md`-ből:
   - a `## Global Constraints` fejezetet, munkamenetenként egyszer;
   - a `## $ARGUMENTS. szakasz` címsortól a következő `## ` címsorig tartó részt;
   - a szakasz `Consumes` soraiban hivatkozott korábbi feladatok **Interfaces** blokkját, a feladat többi részét nem.
4. Ha a szakaszban már van `- [x]` lépés, az első `- [ ]` lépésnél folytasd. Az előző szakasz ellenőrzésének is pipáltnak kell lennie; ha nem az, állj meg, és jelezd.

## 2. Feladatonként

- Először a feladat **Files** és **Interfaces** blokkját olvasd el.
- A korábbi feladatok kódját ne nyisd meg egészben. A szükséges aláírást `grep -n "def \|class "` paranccsal keresd meg.
- Ha egy lépés a PLAN.md, az ARCHITECTURE.md vagy a FELADAT.md egy fejezetére hivatkozik, csak azt a fejezetet olvasd be (címsor `grep -n`, majd `Read` `offset`/`limit` paraméterrel).
- A lépéseket a terv sorrendjében hajtsd végre: hibás teszt → futtatás (FAIL) → kód → futtatás (PASS).
- Futtatáskor előbb csak a feladat tesztfájlját futtasd. A feladat végén a teljes csomagot `-q` kapcsolóval, utána a `ruff` és a `mypy` parancsot.
- Ha egy teszt váratlanul bukik el, az okot a `superpowers:systematic-debugging` szerint keresd. Ha két javítási kísérlet után is bukik, állj meg, és írd le, mit találtál.

## 3. A terv vezetése

- Egy lépés ellenőrzése után azonnal pipáld ki: `- [ ]` → `- [x]` az `IMPLEMENTATION.md`-ben. Csak a jelölőnégyzetet módosítsd.
- A terv tartalmát, a PLAN.md-t és az ARCHITECTURE.md-t nem írod át. Ha a terv hibás vagy nem kivitelezhető, állj meg, írd le az okát, és javasolj módosítást.

## 4. Commit-pont

Állj meg, és ennyit írj:

1. a módosított és létrehozott fájlokat;
2. a tesztek, a `ruff` és a `mypy` eredményét egy-egy sorban, a lefuttatott parancsokkal;
3. a javasolt commitüzenetet egy kódblokkban, a tervben szereplő üzenetből kiindulva, a tényleges változáshoz igazítva.

Ezután várj. A felhasználó commitol, és ő jelzi, hogy folytathatod.

## 5. A szakasz vége

1. Futtasd le a `### $ARGUMENTS. szakasz ellenőrzése` minden pontját, és pipáld ki őket.
2. Az eredményt foglald össze: idézd a parancsok kimenetét a lényeges sorokra rövidítve, sorold fel az eltéréseket és a nyitott kérdéseket.
3. Állj meg. A következő szakaszt ne kezdd el.

## Takarékosság

A CLAUDE.md „Takarékosság” szabályai érvényesek. Ezen felül a szakaszon kívüli fájlokat ne fedezd fel.
