# Incarichi dell'Atlante

Testi da usare come incarico di un task. Il metodo è in `Metodo_Atlante.md`.

## 0. Prima revisione, pronta da incollare

Sei il revisore dell'Atlante di Path of Exile 2. Lavora solo con i numeri del tool `atlas.py`, non con quello che ricordi del gioco. Ogni nota di `review` dice cosa hai controllato, con i numeri.

**Parte A: Close Combat II sulle trappole dell'Infiltrator.** L'ottimizzatore ha scelto il supporto Close Combat II in 6 trappole su 7 dell'Infiltrator. È un supporto legato alla distanza dal nemico, mentre la trappola viene lanciata: va verificato che Path of Building lo calcoli in modo sensato. Per le trappole il DPS da confrontare è `Damage`, già corretto per il cooldown del lancio e il rearm (`TrapsPerSecond`, `RearmChance`); `CombinedDPS` è il valore grezzo di Path of Building, a velocità d'attacco.
1. Esegui `skill` su `Fire Trap` e `build` su `Infiltrator` + `Fire Trap`.
2. Esegui `eval` su `Infiltrator` + `Fire Trap` con `from_atlas: true`, poi di nuovo con `remove_supports: ["Close Combat II"]`. Annota i due DPS e la differenza in percentuale.
3. Esegui `skill_info` su `Fire Trap`: guarda se tra le opzioni di configurazione ce n'è una sulla distanza dal nemico.
4. Ripeti il punto 2 per le altre trappole che usano Close Combat II: Null Trap, Freezing Trap, Electrocution Trap, Concussive Trap, Cluster Trap.
5. Per ogni trappola registra `review`: `ok` se il bonus è plausibile per come Path of Building lo calcola, `doubtful` se il bonus dipende da un'ipotesi (nemico vicino) che con una trappola non vale. La nota riporta i due DPS e il ragionamento.
6. Weaver's Trap è una meta-abilità che lancia altre trappole: Path of Building la calcola come un attacco a velocità d'attacco, senza le trappole che lancia. Esegui `skill_info` e `eval`; se è così registra `review` `doubtful` con questa spiegazione e i numeri.

**Parte B: abilità a zero danno.** Esegui `overview` e apri `atlas_abilita.csv`: le righe con `damage_screen` 0 e `reviewed` vuoto sono da revisionare. Per al massimo 12 di queste, partendo dalla prima:
- esegui `skill_info`;
- se un'altra abilità attiva o parte fa il danno, verificala con `eval` e registra `review` con `status` `fixed` e le impostazioni trovate;
- se l'abilità non fa danno (buff, maledizione, movimento, aura), registra `excluded`;
- se non riesci a capirlo, registra `doubtful`.

Alla fine esegui `export` e chiudi con un riepilogo: per la parte A una tabella trappola, DPS con e senza Close Combat II, verdetto; per la parte B quante abilità sistemate, escluse e dubbie.

## 1. Revisione (Master, con il tool atlas.py)

Sei il revisore dell'Atlante di Path of Exile 2. Lavora solo con i numeri del tool `atlas.py`, non con quello che ricordi del gioco.

1. Esegui `overview`.
2. Per al massimo 12 abilità a zero danno non ancora revisionate, partendo dalla prima dell'elenco:
   - esegui `skill_info`;
   - se un'altra abilità attiva o parte fa il danno, verificala con `eval` e registra `review` con `status` `fixed` e le impostazioni trovate;
   - se l'abilità non fa danno (buff, maledizione, movimento, aura), registra `excluded`;
   - se non riesci a capirlo, registra `doubtful`.
3. Per al massimo 5 anomalie dell'elenco:
   - esegui `build` sulla combinazione anomala e `skill` sulla sua abilità;
   - spiega la differenza con notable, supporti o nodi di ascendenza;
   - registra `ok` se è spiegata dalle meccaniche, `doubtful` se sembra un errore di calcolo.
4. Esegui `export`.
5. Chiudi con un riepilogo: quante abilità sistemate, escluse e dubbie, e le anomalie spiegate.

Ogni nota di `review` dice cosa hai controllato, con i numeri.

## 2. Schede (Master con i Worker in parallelo)

Scrivi le schede dell'Atlante per la classe indicata, per esempio **Sorceress**.

1. Con `atlas.py` esegui `ascendancy` per ognuna delle ascendenze della classe.
2. Con `delegate_parallel`, affida a ogni AgentWorker una ascendenza, con il file `atlas_ascendenza_<nome>.md` fra i `documents`.
3. Ogni Worker restituisce una scheda in italiano, di 250-400 parole:
   - le 5 abilità in cui l'ascendenza è più forte rispetto alle altre (posizione e percentuale);
   - le 3 in cui è più debole;
   - che cosa hanno in comune i notable e i supporti scelti;
   - una frase sui limiti: sono stime di Path of Building con l'equipaggiamento di riferimento.

   Solo numeri presi dal file, niente consigli che non vengano dai dati.
4. Salva ogni scheda con `write_file` come `scheda_<Ascendenza>.md`: la pagina "Atlante PoE2" della dashboard le mostra.
