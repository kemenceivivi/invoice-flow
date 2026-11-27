## 1. Technológiai stack és architektúra meghatározása

A feladatleírást az OpenRouter API-kulcs eltávolítása után adtam át Claude-nak. Kódgenerálás előtt átbeszéltük a technológiai lehetőségeket az egyszerűség, a karbantarthatóság és a bővíthetőség szempontjából.

Backend oldalon elfogadtam a Python + FastAPI + SQLite kombinációt, mivel jól illeszkedik a feladathoz, és nem igényel összetett infrastruktúrát.

Claude kezdetben Jinja2-alapú frontendet javasolt, azonban a típusbiztonság, a komponensalapú felépítés és a későbbi bővíthetőség miatt a React + Vite + TypeScript mellett döntöttem.

Az architektúra kialakításánál a frontend és a backend elkülönítésére, a REST API-n keresztüli kommunikációra és az egyszerű Dockeres futtatásra törekedtem.

A további technológiai döntéseket a konkrét fejlesztési igények alapján, a következő szakaszokra hagytam, elkerülve a túltervezést.