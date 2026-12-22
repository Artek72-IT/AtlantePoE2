# Metodo dell'Atlante di Path of Exile 2

L'Atlante calcola ogni abilità di danno con ogni ascendenza, con Path of Building (PoE2, versione 0.26.0, albero 1_0) usato senza interfaccia. Nessun modello sceglie i numeri: li calcola un ottimizzatore locale, uguale per tutte le combinazioni. Gli agenti rivedono i casi che il calcolo automatico non gestisce bene e scrivono le schede.

## Cosa viene calcolato

- **Combinazioni:** ogni abilità che fa danno con l'equipaggiamento di riferimento (188 su 290) per ognuna delle 27 ascendenze: 5076 combinazioni.
- **Personaggio:** livello 90, 113 punti passivi, 8 punti di ascendenza.
- **Ottimizzazione**, per ogni combinazione:
  1. sceglie fino a 5 gemme di supporto, una per famiglia come nel gioco, provando tutte quelle compatibili;
  2. spende i punti dell'albero scegliendo ogni volta il notable, keystone o piccolo nodo con il guadagno migliore per punto speso (percorso fino a 12 punti);
  3. spende tutti gli 8 punti di ascendenza;
  4. rifà la scelta dei supporti con l'albero finito.
- **Punteggio:** DPS × √EHP (vita effettiva), quindi conta anche la difesa. Una build che non soddisfa i requisiti di attributo è penalizzata, così l'ottimizzatore prende gli attributi necessari.
- **Nodi attributo (+5 a un attributo):** prima coprono i requisiti di Forza, Destrezza e Intelligenza di arma e gemme; gli altri vanno all'attributo che dà il punteggio migliore. Le scelte sono salvate nell'Atlante (`attributes`) e `eval` con `from_atlas` le riapplica. Dal 18/12/2026; prima erano tutti su Forza.
- **Danno:** il DPS combinato dell'abilità; per i minion, il DPS dei minion se è più alto.

## Come si avvia il calcolo

Dalla scheda **Atlante PoE2** della dashboard, pannello *Calcolo*. Si sceglie cosa calcolare, ogni campo vuoto vale "tutti":
- **Classe** e **Ascendenza** (l'elenco delle ascendenze segue la classe);
- **Arma**: l'equipaggiamento di riferimento, per esempio Pugnale e scudo o Talismano;
- **Punti**: i punti dell'albero passivo, da 24 a 123 (livello = punti − 23). L'Atlante di riferimento è a 113 punti (livello 90); con un altro numero di punti si crea un Atlante a parte (`atlas_p<punti>.jsonl`, `builds_p<punti>`), che non tocca quello di riferimento. Sopra le schede, «Albero a» sceglie quale Atlante mostrare;
- **Tipo**: un tag di Path of Building, per esempio Trappole, Viverna, Orso, Lupo mannaro, Fuoco, Minion;
- **Abilità**: una sola abilità, tra quelle di quell'arma e di quel tipo;
- **Motori** in parallelo (predefinito 4) e, se serve, il ricalcolo delle abilità sistemate dai revisori.

Sotto i campi la pagina dice quante combinazioni risultano, quante mancano e il tempo stimato. Esempi: Shadow + Trappole sono 14 combinazioni, Druid + Viverna 10. Con *Calcola…* il Manager mostra cosa verrà eseguito e chiede conferma; il calcolo gira senza modelli e senza token, isolato come i tool privati. Le combinazioni già riuscite vengono saltate e quelle fallite rifatte; con la spunta *Ricalcola anche quelle già calcolate* si rifanno anche quelle riuscite (per esempio dopo una correzione del motore) e il nuovo risultato sostituisce il vecchio, quindi un calcolo fermato o interrotto riprende da dove era. Il pannello mostra l'avanzamento e la mappa si aggiorna ogni 25 combinazioni.

Ogni combinazione usa un motore Path of Building nuovo, così il risultato non dipende dall'ordine di calcolo: la stessa combinazione dà sempre lo stesso numero. Tempi su questo PC (4 core veloci e 4 a basso consumo): circa 90 secondi per combinazione e per motore, e oltre 4 motori il totale quasi non migliora. Con 4 motori: un'ascendenza con tutte le 188 abilità circa 1 ora e 10 minuti, tutto l'Atlante circa 32 ore.

## Equipaggiamento di riferimento

Le stesse regole per tutti, senza scelte fatte a mano per una build (`gen_gear.py`):

- **Armi:** per ogni tipo d'arma, la base di fine gioco con solo danno fisico e il DPS fisico più alto. Stesse modifiche per tutte: 120% danno fisico aumentato, danno fisico aggiunto (1,5 volte per le armi a due mani), 12% velocità d'attacco, +25% bonus al danno critico, +2 ai livelli delle abilità da mischia (o da proiettile per archi e balestre).
- **Trappole:** le abilità trappola si lanciano con un'arma Trap, a due mani: Heavy Trap con le stesse modifiche d'attacco, senza il bonus ai livelli. Path of Building non la indica come arma richiesta dalle gemme, quindi l'Atlante la assegna a tutte le abilità con il tag Trap. Unica eccezione alla regola «niente implicite»: l'arma trappola tiene le sue implicite, perché definiscono come funzionano le trappole (Heavy Trap: «Trap Rearm time is 4 seconds», «Traps have 100% Surpassing Chance to Rearm»); resta fuori solo l'abilità concessa (Shrapnel Trap). Dal 21/12/2026.
- **Tipo d'arma delle trappole (correzione nostra a Path of Building, dal 21/12/2026):** le operazioni a 64 bit sui flag di Path of Building (`OR64`/`AND64`/`XOR64`) sbagliano quando è acceso il bit 31, che è il flag dell'arma Trap: l'arma trappola risultava insieme a una mano, a due mani, da mischia e a distanza, e prendeva i bonus di ogni tipo d'arma (per esempio «Damage with One Handed Weapons»). Il motore le sostituisce con versioni corrette all'avvio (`headless.lua`); le build senza arma trappola non cambiano.
- **Danno delle trappole (correzioni nostre a Path of Building, dal 18/12/2026):** Path of Building calcola l'esplosione della trappola alla velocità d'attacco e ignora il cooldown del lancio. L'Atlante usa invece il danno di un'esplosione × trappole lanciate al secondo (1/cooldown, ridotto dal recupero del cooldown) × (1 + probabilità di rearm; Path of Building la limita al 100%, l'Atlante no, perché una probabilità «Surpassing» oltre il 100% dà un secondo rearm in proporzione). In più: i nodi "Hazard Damage" valgono anche per l'esplosione, le righe "Hazards/Traps have X% Surpassing Chance to Rearm" contano come rearm, e i notable "per Hazard attivato di recente / negli ultimi 8 secondi" usano il numero di trappole calcolato. Restano fuori dal calcolo: cariche di cooldown in più (+1 Cooldown Use: contano solo per il burst), limite di trappole, bonus alla rottura dello Stealth dell'Infiltrator, Dart Traps di Lord's Labyrinth, detonatori di Leave No Trace. Nel risultato: `TrapsPerSecond`, `RearmChance`, `TrapFactor`; `CombinedDPS` resta il valore di Path of Building, `Damage` è quello corretto.
- **Armi a una mano** (lancia, pugnale, mazza con scudo): con lo scudo torre di riferimento, che dà solo vita.
- **Incantatori:** bacchetta (+3 ai livelli degli incantesimi, 100% danno degli incantesimi, 25% velocità di lancio) e focus. **Minion:** bacchetta e focus con le modifiche equivalenti per i minion.
- **Armature e gioielli:** uguali per tutti. Basi miste armatura/evasione/scudo energetico, circa 2000 punti vita, resistenze elementali al 75% senza bisogno della seconda mano, 20% al caos, attributi.
- **Nessun implicit**, né delle armi né delle armature: anche le abilità concesse dalle basi sono escluse, per tutti allo stesso modo. Eccezione: l'arma trappola (vedi Trappole).

## Come leggere i numeri

- **Confrontare le ascendenze per la stessa abilità.** Hanno lo stesso equipaggiamento, quindi il confronto è equo. Abilità con armi diverse non si confrontano: le differenze dipendono anche dalle armi di riferimento.
- **Sono stime di Path of Building**, non misure nel gioco: non contano movimento, posizionamento, meccaniche dei boss o scorrevolezza.
- **Ogni build si può verificare:** il tool salva il codice di importazione di Path of Building di ogni combinazione.

## Revisioni

Alcune abilità non si calcolano bene da sole:
- totem e balliste, il cui danno sta in una seconda abilità;
- abilità "meta" che usano un'altra gemma;
- abilità a stadi o legate a configurazioni.

I revisori le esaminano con il tool `atlas.py` e registrano un verdetto:
- **sistemata**, con le impostazioni giuste, ricalcolata alla prossima esecuzione;
- **esclusa**, se non fa danno o non si può calcolare;
- **corretta**, se un risultato anomalo è spiegato;
- **dubbia**, se serve una persona.

Ogni verdetto ha una nota con le prove.

Progetto non ufficiale, non affiliato a Grinding Gear Games né a Path of Building.

## Combo di trappole (Weaver's Trap, dal 21/12/2026)

Weaver's Trap da sola non fa danno (in Path of Building ha «base_deal_no_damage»): lancia insieme le trappole incastonate, consumandone i cooldown. Path of Building la calcolava come un attacco normale (circa 20.000 DPS, un numero che non esiste nel gioco). L'Atlante la calcola come **combo** delle 5 trappole che può contenere (Null, Fire, Freezing, Concussive, Electrocution): il danno di ogni trappola, ognuna con il suo cooldown di lancio e il suo rearm, sommato. I supporti del gruppo valgono per tutte le trappole (supporti in comune) e l'albero è unico. Non è modellato: il tempo di lancio di Weaver's Trap che limita i lanci, e gli effetti dell'ordine delle trappole (per esempio Concussive prima delle altre). La revisione `fixed` di Weaver's Trap registra la combo (`combo` in `reviews.json`); ogni riga calcolata riporta il DPS di ciascuna trappola (`combo`).

## Abilità attivate dalla distanza percorsa (Ancestral Cry, dal 21/12/2026)

Ancestral Cry è un warcry che non fa danno: mentre incarni Kaom attiva Volcanic Steps ogni 1,2 m percorsi («ancestral_cry_triggers_shockwave_every_X_units_travelled» = 12 unità) e Volcanic Eruption sui colpi in mischia. L'Atlante conta Volcanic Steps. Path of Building la calcola alla velocità d'attacco; l'Atlante usa invece i passi al secondo: velocità base di movimento **3,7 m/s (ipotesi, Path of Building non la fornisce)** × modificatore di movimento della build × **metà del tempo in movimento** (combattimento misto, scelta dell'utente) ÷ 1,2 m. Una richiesta può cambiarli con `config` `atlasMoveSpeed` e `atlasMoveShare`. Non modellato: la durata del warcry e la Glory necessaria per attivarlo (ottenuta incendiando i nemici), quindi il valore vale mentre Kaom è attivo.

## Tipi di danno (dal 21/12/2026)

Ogni build ha la ripartizione del suo danno per tipo (`SharePhysical`, `ShareFire`, `ShareCold`, `ShareLightning`, `ShareChaos`, in percentuale): i colpi divisi secondo il danno medio di ogni tipo dopo le conversioni, ignite e terreno in fiamme come fuoco, bleed come fisico, poison, terreno caustico e decay come caos, il danno nel tempo dell'abilità secondo il suo tipo. Per Weaver's Trap è la media delle trappole pesata sul loro DPS. Il comando `best` del tool e la scheda «Migliori per tipo» della pagina cercano le build migliori per tag della gemma (che dice di che tipo è l'abilità in partenza) o per quota reale di un tipo di danno (che dice cosa fa la build finale): per esempio Forge Hammer ha il tag Fire ma fa danno fisico. Elementale = fuoco + freddo + fulmine. 
**Ottimizzare per un tipo di danno.** Il calcolo può anche massimizzare solo il DPS di un tipo (fisico, fuoco, freddo, fulmine, caos o elementale = i tre insieme): il punteggio dell'ottimizzatore usa DPS totale × quota del tipo, quindi sceglie conversioni, supporti e nodi di quel tipo anche quando una build di altro tipo farebbe più danno in totale. I risultati sono un Atlante a parte (`atlas_cold.jsonl`, `atlas_p65_fire.jsonl`…, con le build in `builds_cold/`…), in cui il DPS che conta è quello del tipo (`TypeDamage`) e il totale resta in `Damage`. Si sceglie con «Ottimizza per» nel calcolo della pagina e si guarda con il selettore «Atlante».

## Flag delle abilità e attributi misti (dal 22/12/2026)

**Flag mancanti.** Path of Building ha 535 insiemi di statistiche delle abilità 1.0 con i flag di base vuoti (tra cui Fire Trap, Freezing Trap, Null Trap, Blade Vortex, Cyclone, Molten Forge). Ricostruisce solo colpo e attacco, quindi quelle abilità non avevano i flag area, incantesimo, mischia o proiettile e i nodi passivi di quel danno non contavano: «increased Area Damage» non faceva nulla all'esplosione di una trappola, «Melee Damage» nulla a Cyclone. Il motore ora li ricava dall'abilità: area dalla statistica del gioco `is_area_damage`, proiettile da `base_is_projectile`, incantesimo dal tipo Spell (non per gli attacchi), mischia dal tipo Melee (solo per gli attacchi). Gli insiemi che hanno già i flag restano come li dà Path of Building. Prova: Impact Force (+25% Attack Area Damage) aggiunge circa il 3% a Fire Trap e Freezing Trap, prima lo 0%.

**Attributi misti.** I nodi attributo andavano quasi tutti sullo stesso attributo, con gli altri solo fino ai requisiti delle gemme. Un attributo però può smettere di rendere prima dell'ultimo nodo: la Destrezza di un attacco dà precisione fino al 100% di probabilità di colpire, poi niente; la Forza dà vita. Alla fine dell'ottimizzazione il motore sposta gruppi di nodi (metà, poi meno, fino a uno) da un attributo all'altro finché il punteggio cresce. Esempio: Cyclone del Knight a 65 punti aveva 20 nodi su Destrezza e 1 su Forza; ora 6 e 8, e con i flag corretti passa da 14.253 a 21.288 DPS.
