# Atlante delle combo di Path of Exile 2

*English summary below.*

**Serve a trovare la build con il DPS più alto.** Scegli un'abilità di Path of Exile 2 e l'Atlante ti dice quale ascendenza la usa meglio, con l'albero passivo, i nodi dell'ascendenza e le gemme di supporto che massimizzano il danno. Oppure parti da un'ascendenza e trovi le abilità che rendono di più con lei.

Per ogni abilità che fa danno e per ogni ascendenza, l'Atlante ottimizza la build in locale con [Path of Building PoE2](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2), avviato senza interfaccia, con lo stesso equipaggiamento di riferimento per tutti. Così le ascendenze si confrontano a parità di condizioni. Ogni build si importa in Path of Building con un codice, e il suo albero si apre su poeplanner.com ([docs/Build](docs/Build/BUILD.md)).

Il progetto è nato come caso d'uso di [AgentSwarmManager](https://github.com/Artek72-IT/AgentSwarmManager). Il calcolo lo fa il motore locale; gli agenti del Manager fanno da revisori, controllando i risultati strani e scrivendo le schede. Il motore e il tool funzionano però anche da soli.

> **Cosa sono questi numeri.** Sono stime di Path of Building con un equipaggiamento di riferimento uguale per tutti, non build pronte per il gioco. Dove Path of Building sbaglia o non modella una meccanica, il motore applica una correzione dichiarata (vedi sotto). Le ascendenze vanno confrontate dentro la stessa abilità: tra armi diverse il confronto non è equo.

## Cosa c'è

| Cartella | Contenuto |
|---|---|
| `atlas/` | Il tool: `atlas.py` (comandi su un JSON da stdin, guida in `GUIDA.md`), `atlas_run.py` (calcolo dell'Atlante), `engine/` (motore Lua: `atlas_engine.lua`, `headless.lua`, `gear_profiles.lua`), `poeplanner.json` (tabelle per i link a poeplanner.com) |
| `atlas/data/` | I risultati: `atlas.jsonl` (113 punti passivi, livello 90), `atlas_p<punti>.jsonl` per altri punti, `builds*/` (le build in XML di Path of Building), `reviews.json` (le revisioni), `web/` (i dati della pagina) |
| `web/atlante/` | La pagina web dell'Atlante: un add-on del Manager, che si può anche aprire da sola con i file di `atlas/data/web` |
| `docs/` | `Metodo_Atlante.md` (metodo e correzioni), `Incarichi_Atlante.md` (incarichi per gli agenti revisori), `Build/` (codici da importare in Path of Building e link all'albero su poeplanner.com) |
| `build-tools/` | `luahost.c` (il piccolo programma che avvia LuaJIT di Path of Building), `gen_gear.py` (genera `gear_profiles.lua`) |
| `scripts/sync.py` | Copia l'Atlante da questo repository a un progetto del Manager e viceversa |

## Correzioni a Path of Building

Sono tutte nel motore; i file di Path of Building non vengono modificati. I dettagli sono in [docs/Metodo_Atlante.md](docs/Metodo_Atlante.md).

- **Operazioni sui flag a 64 bit.** `OR64`/`AND64`/`XOR64` sbagliano quando è acceso il bit 31, che è il flag dell'arma trappola. Senza correzione l'arma trappola risultava insieme a una mano, a due mani, da mischia e a distanza.
- **Trappole.** Il danno è contato con il cooldown del lancio e con il rearm, compreso il rearm "Surpassing" oltre il 100%. Path of Building calcola l'esplosione alla velocità d'attacco. Anche le righe di rearm dei nodi, che Path of Building non leggeva, vengono lette.
- **Arma trappola** con le sue implicite (Heavy Trap: rearm al 100%).
- **Weaver's Trap** calcolata come combo delle 5 trappole che lancia.
- **Volcanic Steps (Ancestral Cry)** calcolata con i passi al secondo invece che alla velocità d'attacco. Qui ci sono due ipotesi dichiarate: velocità base 3,7 m/s e metà del tempo in movimento.
- **Nodi attributo** ("+5 a un attributo") assegnati prima ai requisiti dell'equipaggiamento e delle gemme. Path of Building li mette tutti su Forza.

## Installazione

Servono Windows, Python 3 e MinGW (gcc).

1. Scarica [Path of Building PoE2](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/releases) **0.26.0** e copia la cartella del programma in `atlas/pob/`. Le immagini non servono.
2. Compila l'host LuaJIT con la `lua51.dll` di Path of Building:
   ```powershell
   gcc -O2 build-tools/luahost.c -o atlas/engine/luahost.exe atlas/pob/lua51.dll
   ```
3. Prova un comando:
   ```powershell
   '{"command": "build", "ascendancy": "Infiltrator", "skill": "Null Trap"}' | py -I atlas/atlas.py
   ```

Con una versione diversa di Path of Building i risultati possono cambiare, e alcune correzioni potrebbero non servire più o non funzionare.

## Uso

- **Leggere l'Atlante:** `atlas.py` riceve un JSON su stdin. I comandi principali sono `overview`, `skill`, `ascendancy`, `build`, `eval` (una build senza ottimizzare), `optimize`, `skill_info`, `search_tree` ed `export`, con opzione `points` da 24 a 123. L'elenco completo è in [atlas/GUIDA.md](atlas/GUIDA.md).
- **Cercare per tipo di danno:** `{"command": "best", "damage_type": "Cold", "min_share": 70}` dà le build migliori che fanno almeno il 70% di danno da freddo; `"tag": "Elemental"` filtra per i tag della gemma. Nella pagina c'è la scheda «Migliori per tipo», e i link all'albero si aprono con un clic (Manager con il supporto ai link esterni degli add-on).
- **Ottimizzare per un tipo di danno:** nel calcolo della pagina, «Ottimizza per» (fisico, fuoco, freddo, fulmine, caos, elementale) fa massimizzare all'ottimizzatore solo il DPS di quel tipo, scegliendo conversioni e supporti di quel tipo; i risultati sono un Atlante a parte (`atlas_fire.jsonl`…), scelto con il selettore «Atlante». Dal tool: `"optimized_for": "Fire"` in ogni comando.
- **Calcolare:** `atlas_run.py optimize --pob atlas/pob --out atlas/data --tool atlas [--asc Titan] [--skills "Fire Trap"] [--points 65] [--jobs 4] [--force]`. Ogni combinazione richiede da uno a qualche minuto.
- **Con AgentSwarmManager:** `py -I scripts/sync.py to-project <cartella del progetto>` installa il tool, la pagina e i documenti; `from-project` riporta qui i dati calcolati. Il tool privato gira nell'AppContainer del Manager; il calcolo lungo parte dalla pagina, con conferma.

## Stato

Calcolate finora a 113 punti: le trappole di Infiltrator e Assassin, Ancestral Cry e Arcane Parry su tutte le 27 ascendenze. Calcolate anche alcune trappole a 50 e 65 punti. Il resto dell'Atlante è da calcolare: sono circa 190 abilità che fanno danno × 27 ascendenze.

## Crediti e licenza

- Il calcolo è di [Path of Building Community (PoE2)](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2), con licenza MIT, che non è incluso in questo repository. I dati di gioco vengono da Path of Building.
- I link all'albero passivo puntano a [poeplanner.com](https://poeplanner.com/poe2/).
- Path of Exile 2 è un marchio di Grinding Gear Games. Questo è un progetto amatoriale, non commerciale e non affiliato.
- Il codice di questo repository è distribuito con licenza MIT (vedi `LICENSE`).

---

## English summary

The **Path of Exile 2 Combo Atlas** finds the highest-DPS build: pick a skill and it tells you which ascendancy uses it best, with the passive tree, ascendancy nodes and support gems that maximise damage (or pick an ascendancy and find its best skills). Every build comes with a Path of Building import code and a poeplanner.com link. It optimises each combination (passive tree, ascendancy, supports) with a headless [Path of Building PoE2](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2) and the same reference gear for everyone. The engine fixes or models what Path of Building gets wrong, and each fix is documented in `docs/Metodo_Atlante.md` (in Italian):
- 64-bit flag operations that made trap weapons count as every weapon type;
- trap cooldown and rearm;
- Weaver's Trap as a combo of the traps it throws;
- distance-triggered skills;
- attribute node choices.

Setup: copy Path of Building PoE2 0.26.0 to `atlas/pob/`, build `luahost.exe` with gcc from `build-tools/luahost.c`, then pipe JSON commands to `atlas/atlas.py`. The numbers are estimates for comparing ascendancies within one skill, not ready-made builds. Not affiliated with Grinding Gear Games. MIT licence.
