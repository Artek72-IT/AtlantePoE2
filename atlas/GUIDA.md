## Purpose
Reads the Path of Exile 2 Atlas (every damaging skill with every ascendancy, each optimised by Path of Building with the same reference gear) and runs Path of Building to check a build, a skill or a hypothesis; records the reviewers' verdicts.

## Input

Pass one JSON object as `input`. Every command also takes an optional `optimized_for` (`Physical`, `Fire`, `Cold`, `Lightning`, `Chaos` or `Elemental`): it works on the Atlas optimised for that damage type, where the optimiser maximised the DPS of that type only (choosing conversions and supports of that type) and `Damage` in the rankings is that type's DPS (`TypeDamage`; the total stays in `stats.Damage`). Without it, the Atlas optimised for the total DPS. Every command takes an optional `points`: the passive points of the Atlas to read, 24 to 123 (level = points - 23). Without it, the reference Atlas: 113 points, level 90. Other points have their own Atlas, computed from the page; `overview` says which exist. Files saved for other points end in `_p<points>`. Commands:

| `input` | What it does |
|---|---|
| `{"command": "overview"}` | Counts, the anomalies to review (failed combinations, one ascendancy more than 3 times the median of its skill, warnings), the skills at zero damage not yet reviewed, the best ascendancy per skill. Saves `atlas_panoramica.md`, `atlas_anomalie.csv`, `atlas_abilita.csv` (every skill with gear, weapon, tags). |
| `{"command": "skill", "skill": "Spark"}` | The ascendancies ranked for one skill: DPS, share of the best, EHP, life, energy shield, supports, notables. Saves `atlas_abilita_<skill>.md` and `.csv`. |
| `{"command": "ascendancy", "ascendancy": "Titan"}` | The skills ranked for one ascendancy. Saves `atlas_ascendenza_<name>.md` and `.csv`. |
| `{"command": "build", "ascendancy": "Titan", "skill": "Boneshatter"}` | One build in detail: stats, resistances, attributes, supports, notables, points, warnings. Saves `<name>.md`, the Path of Building XML and `<name>_pob.txt`, the import code for Path of Building. Also writes `*_poeplanner.txt`: a poeplanner.com link with the passive tree and the ascendancy (no gems or gear). |
| `{"command": "best", "damage_type": "Cold", "min_share": 70}` | The best builds across skills and ascendancies, ranked by DPS, with the share of each damage type (Physical, Fire, Cold, Lightning, Chaos: hits by type, ignite as fire, bleed as physical, poison as chaos). Filters, all optional: `tag` (a skill gem tag such as `Cold`, `Minion`, `Projectile`; `Elemental` = Fire, Cold or Lightning), `damage_type` (one type or `Elemental`) with `min_share` (percent, default 50), `ascendancy`, `skill`, `limit` (default 30). Saves `atlas_migliori_<filters>.md`. |
| `{"command": "skill_info", "skill": "Artillery Ballista"}` | What the skill gem can calculate: its active skills (`active_skill`, for example a totem and the skill it uses) and their parts (`skill_part`), with the damage of each, and the configuration options Path of Building has for it. |
| `{"command": "eval", "skill": "...", "ascendancy": "..."}` | Computes one build without optimising, in a few seconds. Optional: `supports` (list of support gem names), `nodes` (passive node ids), `active_skill`, `skill_part`, `stages`, `extra_skills` (skills a meta skill uses, such as the Mace skill of Ancestral Warrior Totem), `config` (`{"var": value}` from `skill_info`), `gear` (a profile name), `level`. `from_atlas: true` starts from the computed combination (its passive nodes and supports); with `remove_supports` (a list of names) the same build without those supports, to measure what one support gives. With `from_atlas` the attribute choices of the build (`attributes`: Strength, Dexterity or Intelligence of each attribute node) are applied too; when `nodes` is given, the attribute nodes are chosen again: first the attribute requirements, then the attribute with the best score. Saves the XML and the import code as `prova_*`. |
| `{"command": "optimize", "skill": "...", "ascendancy": "..."}` | Optimises one combination again (supports, passive tree, ascendancy), with the same optional fields; up to about a minute and a half. Use it only to test a fix, not to rebuild the Atlas. |
| `{"command": "search_tree", "ascendancy": "Stormweaver", "query": "lightning", "limit": 30}` | Notables and keystones whose name or text contains `query`, with their cost in points from the class start. |
| `{"command": "review", "skill": "...", "status": "fixed", "note": "...", ...}` | Records the verdict on a skill. `status`: `ok` (the result is right), `fixed` (with the settings given here, `active_skill`, `skill_part`, `stages`, `extra_skills`, `config`, `gear` (a reference gear other than the skill's own, e.g. `shield_mace` for a shield skill), `combo` (for a meta trap such as Weaver's Trap: the traps it throws together, at most 5; their damage is added up, each with its own cooldown and rearm, with the supports in common), the skill deals damage: the tool checks it and refuses otherwise), `excluded` (not a damage skill, or Path of Building cannot compute it), `doubtful` (needs a person). `note` (required, at most 1500 characters): what you checked and why. A new review replaces the earlier one. Fixed skills are recomputed at the next Atlas run, which the user starts. |
| `{"command": "compute", ...}` | The full Atlas computation. It runs only as a long run that the user starts and confirms from the Atlas page of the dashboard; with `run_tool` it is refused. Options: class, ascendancy, gear, tag, skill, jobs, `redo` (the skills fixed by a review), `force` (the chosen combinations even if already computed; the new row replaces the old), `points` (passive points, default 113). |
| `{"command": "export"}` | Writes the data of the web pages: `atlas_dati_<class>.json` and `atlas_revisioni.json`. |

## How to review

Start from `overview`. For a skill at zero damage, run `skill_info`: if another active skill or part deals the damage, check it with `eval` and record `fixed` with those settings; if the skill only buffs, curses or moves, record `excluded`. For an anomaly, run `build` on it and on the median ascendancy of the same skill and find which notables, supports or ascendancy nodes make the difference; record `ok` if the difference is explained by the game's mechanics, `doubtful` if it looks like a calculation error. Base every verdict on numbers from this tool, not on memory of the game: the game changes with every patch.

## Limits

The numbers are Path of Building's estimates with the reference gear, not measurements in the game. Damage of different weapon types is not comparable: compare ascendancies within one skill. Each call starts Path of Building again (about 3 seconds).

## Output

A text summary on stdout and the files above, saved in TaskFiles. Exit code 3 means the request was refused; the reason is in the output.

## Example

```
run_tool name=atlas.py input={"command": "skill", "skill": "Lightning Arrow"}
```
