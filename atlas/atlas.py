"""Private tool of the Path of Exile 2 Atlas: reads the computed Atlas and runs Path of Building without its interface.

The Manager runs it with one JSON request on stdin, ASM_PRIVATE_DIR set to this tool's data folder and the working
folder as current directory (files written there are saved in TaskFiles). See GUIDA.md for the commands.

Layout of this folder:  pob/ (Path of Building, without images)   engine/ (luahost.exe and the Lua engine)
Data folder:            atlas.jsonl, skills.json (the computed Atlas), builds/ (XML), reviews.json (reviewers' notes)
"""
import base64
import csv
import json
import os
import pathlib
import re
import statistics
import subprocess
import sys
import zlib

HERE = pathlib.Path(__file__).resolve().parent
POB, ENGINE = HERE / "pob", HERE / "engine"
DATA = pathlib.Path(os.environ.get("ASM_PRIVATE_DIR") or HERE / "data")
WORK = pathlib.Path.cwd()
STAT_KEYS = ["Damage", "TotalEHP", "Life", "EnergyShield", "Mana", "Spirit", "Armour", "Evasion", "CritChance", "Speed"]


class Refused(Exception):
    pass


# Data -----------------------------------------------------------------------------------------------------------------
# Passive points: one per level after the first plus 24 from the quests (points = level + 23). The reference Atlas is
# level 90, 113 points: atlas.jsonl and builds/. Another number of points has its own: atlas_p<points>.jsonl, builds_p<points>/.
# Every command works on the points of its request ("points"), the reference ones by default.
QUEST_POINTS, REFERENCE_POINTS = 23, 113
POINTS = REFERENCE_POINTS
# An Atlas can also be optimised for one damage type ("optimized_for": the optimiser maximised the DPS of that type, not
# the total): atlas[_p<points>]_<type>.jsonl and builds[_p<points>]_<type>/, e.g. atlas_cold.jsonl. "" = total DPS.
OPTIMIZED_TYPES = ["Physical", "Fire", "Cold", "Lightning", "Chaos", "Elemental"]
OPTIMIZED_FOR = ""
ATLAS_FILE = re.compile(r"atlas(?:_p(\d+))?(?:_(physical|fire|cold|lightning|chaos|elemental))?")


def suffix(points=None, kind=None):
    points = points or POINTS
    kind = OPTIMIZED_FOR if kind is None else kind
    return ("" if points == REFERENCE_POINTS else f"_p{points}") + (f"_{kind.lower()}" if kind else "")


def builds_dir(points=None, kind=None):
    return DATA / f"builds{suffix(points, kind)}"


def atlas_sets():
    """Every computed Atlas as (points, damage type optimised for, "" = total), the reference first."""
    sets = []
    for path in DATA.glob("atlas*.jsonl"):
        match = ATLAS_FILE.fullmatch(path.stem)
        if match:
            kind = next((k for k in OPTIMIZED_TYPES if k.lower() == match.group(2)), "")
            sets.append((int(match.group(1) or REFERENCE_POINTS), kind))
    return sorted(sets, key=lambda s: (s[0] != REFERENCE_POINTS, s[1] != "", s[0], s[1]))


def point_sets():
    """The numbers of passive points that have an Atlas optimised for the total DPS, the reference first."""
    return [points for points, kind in atlas_sets() if not kind]


def load_atlas(points=None, kind=None):
    rows = []
    path = DATA / f"atlas{suffix(points, kind)}.jsonl"
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rows.append(json.loads(line))
    # a later run of the same combination replaces the earlier one
    latest = {}
    for row in rows:
        latest[(row["ascendancy"], row["skill"])] = row
    return list(latest.values())


def load_catalogue():
    path = DATA / "skills.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"classes": [], "skills": []}


def load_reviews():
    path = DATA / "reviews.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def damage(row):
    """The DPS the Atlas ranks by: the total, or in an Atlas optimised for a damage type the DPS of that type."""
    if not row.get("ok"):
        return 0
    stats = row.get("stats") or {}
    return (stats.get("TypeDamage") if row.get("damage_type") else stats.get("Damage")) or 0


def pob_code(xml):
    """The import code Path of Building accepts (Import/Export Build): zlib, then URL-safe base64."""
    return base64.urlsafe_b64encode(zlib.compress(xml.encode("utf-8"), 9)).decode("ascii")


# poeplanner.com (PoE2 planner) links ----------------------------------------------------------------------------------
# The link is poeplanner's own binary build (little-endian): build header, passive tree, then empty equipment and skill
# sections, the calculator settings (level) and the notes, gzip-compressed. Only the passive tree is filled in. Some
# nodes are replaced by the class in the 1.0 tree: Path of Building keeps the original id, poeplanner wants the
# replacement, from poeplanner.json (class_overrides). Built and checked against poeplanner v2.10.9.2, tree version 7.
_POEPLANNER = None
_EMPTY_EQUIPMENT_AND_SKILLS = bytes.fromhex("040000" + "ff" * 17 + "0000" + "03000000")


def poeplanner_url(xml, ascendancy, notes=""):
    """The poeplanner.com link of a Path of Building build of the Atlas, or "" when it cannot be written."""
    global _POEPLANNER
    import gzip, re, struct
    if _POEPLANNER is None:
        _POEPLANNER = json.loads((HERE / "poeplanner.json").read_text(encoding="utf-8"))
    data = _POEPLANNER
    spec = re.search(r"<Spec\b[^>]*>", xml or "")
    if not spec or ascendancy not in data["ascendancy_index"]:
        return ""
    spec = spec.group(0)
    class_index, asc_index = data["ascendancy_index"][ascendancy]
    ids = [int(n) for n in (re.search(r'\bnodes="([^"]*)"', spec) or [None, ""])[1].split(",") if n.strip()]
    starts, asc_nodes = set(data["start_nodes"]), set(data["ascendancy_nodes"])
    replace = dict(data["class_overrides"].get(str(class_index), []))
    normal = [replace.get(n, n) for n in ids if n not in starts and n not in asc_nodes]
    ascend = [n for n in ids if n in asc_nodes]
    choices = []
    override = re.search(r"<AttributeOverride\b[^>]*>", xml)
    for value, key in ((1, "strNodes"), (2, "dexNodes"), (3, "intNodes")):
        found = re.search(key + r'="([^"]*)"', override.group(0)) if override else None
        choices += [(int(n), value) for n in (found.group(1).split(",") if found else []) if n.strip()]
    out = bytearray(struct.pack("<HBB", 4, 0, 1))                         # build: version 4, normal, PoE2
    out += struct.pack("<HHBBB", 5, data["tree_version"], class_index, asc_index, 0)
    for group in (normal, []):                                              # tree nodes, cluster nodes
        out += struct.pack("<H", len(group)) + b"".join(struct.pack("<H", n) for n in group)
    out += struct.pack("<H", len(ascend)) + b"".join(struct.pack("<H", n) for n in ascend)
    out += struct.pack("<H", 0)                                             # mastery effects
    out += struct.pack("<H", len(choices)) + b"".join(struct.pack("<HB", n, v) for n, v in choices)
    out += struct.pack("<H", 0)                                             # choice overrides
    out += _EMPTY_EQUIPMENT_AND_SKILLS
    level = int((re.search(r'<Build\b[^>]*\blevel="(\d+)"', xml) or [None, "90"])[1])
    out += struct.pack("<HiihhBH", 3, -1, -1, level, 60, 0, 0)              # calculator: level, resistance penalty
    packed = gzip.compress(notes.encode("utf-8"), mtime=0)
    if len(packed) > 60000:
        packed = gzip.compress(b"", mtime=0)
    out += struct.pack("<H", len(packed)) + packed
    return "https://poeplanner.com/poe2/" + base64.urlsafe_b64encode(bytes(out)).decode()


def build_name(ascendancy, skill):
    return f"{ascendancy}__{skill}".replace(" ", "_").replace("'", "")


def write(name, text):
    (WORK / name).write_text(text, encoding="utf-8", newline="\n")


def find_skill(name):
    catalogue = load_catalogue()
    for skill in catalogue["skills"]:
        if skill["skill"].lower() == str(name).lower():
            return skill, catalogue
    raise Refused(f"unknown skill {name!r}: the skill names are in atlas_abilita.csv (command overview)")


def class_of(ascendancy, catalogue):
    for c in catalogue["classes"]:
        if ascendancy in c["ascendancies"]:
            return c["name"]
    raise Refused(f"unknown ascendancy {ascendancy!r}; known: "
                  + ", ".join(a for c in catalogue["classes"] for a in c["ascendancies"]))


# Engine ---------------------------------------------------------------------------------------------------------------
def engine(requests):
    """Runs the Lua engine on Path of Building for a list of requests; returns the answers."""
    user = WORK / "pob_user"
    user.mkdir(exist_ok=True)
    env = dict(os.environ, POB_USER_PATH=str(user), PATH=str(POB) + os.pathsep + os.environ.get("PATH", ""))
    lines = "".join(json.dumps(r) + "\n" for r in requests)
    done = subprocess.run([str(ENGINE / "luahost.exe"), str(ENGINE / "atlas_engine.lua"), str(ENGINE)], cwd=POB,
                          env=env, input=lines, capture_output=True, text=True, encoding="utf-8", timeout=110)
    answers = [json.loads(line) for line in done.stdout.splitlines() if line.startswith("{")]
    if len(answers) != len(requests):
        raise Refused("Path of Building stopped: " + (done.stderr or done.stdout)[-600:])
    return answers


def build_request(op, req):
    """A request for the engine from the agent's input: skill and ascendancy, with the reviewed skill settings."""
    skill, catalogue = find_skill(req.get("skill"))
    ascendancy = req.get("ascendancy") or ""
    class_name = class_of(ascendancy, catalogue) if ascendancy else (req.get("class") or "Warrior")
    request = {"op": op, "class": class_name, "ascendancy": ascendancy, "level": int(req.get("level") or POINTS - QUEST_POINTS),
               "skill": skill["skill"], "gear": req.get("gear") or skill["gear"]}
    review = load_reviews().get(skill["skill"], {})
    for key in ("active_skill", "skill_part", "stages", "extra_skills", "combo", "config", "gear"):
        value = req.get(key, review.get(key))
        if value not in (None, "", [], {}):
            request[key] = value
    if req.get("from_atlas"):  # start from the computed combination: its passive nodes and supports
        row = next((r for r in load_atlas() if r["ascendancy"] == ascendancy and r["skill"] == skill["skill"]
                    and r.get("ok")), None)
        if not row:
            raise Refused(f"{ascendancy} + {skill['skill']} has not been computed: from_atlas needs a computed combination")
        request["nodes"], request["supports"] = row.get("nodes") or [], row.get("supports") or []
        if row.get("attributes") and "nodes" not in req:   # its attribute choices; other nodes are balanced again
            request["attributes"] = row["attributes"]
    if OPTIMIZED_FOR:   # the Atlas optimised for a damage type: eval reports that type's DPS, optimize aims at it
        request["damage_type"] = OPTIMIZED_FOR
        request["objective"] = {"dps": 1, "ehp": 0.5, "damage_type": OPTIMIZED_FOR}
    for key in ("supports", "nodes", "objective"):
        if key in req:
            request[key] = req[key]
    if req.get("remove_supports"):  # e.g. ["Close Combat II"]: the same build without these supports
        removed = {s.lower() for s in req["remove_supports"]}
        unknown = removed - {s.lower() for s in request.get("supports", [])}
        if unknown:
            raise Refused("not among the supports of this build: " + ", ".join(sorted(unknown)))
        request["supports"] = [s for s in request["supports"] if s.lower() not in removed]
    return request


# Commands -------------------------------------------------------------------------------------------------------------
def overview(req):
    rows, catalogue, reviews = load_atlas(), load_catalogue(), load_reviews()
    skills = catalogue["skills"]
    by_skill = {}
    for row in rows:
        by_skill.setdefault(row["skill"], []).append(row)
    lines = ["# Atlas overview", "", f"- Passive points: {POINTS} (level {POINTS - QUEST_POINTS}); with other points: "
             + (", ".join(str(n) for n in point_sets() if n != POINTS) or "none") + ".",
             f"- Skills in Path of Building: {len(skills)}; dealing damage with the reference gear: "
             f"{sum(1 for s in skills if s['damage'] > 0)}.",
             f"- Ascendancies: {sum(len(c['ascendancies']) for c in catalogue['classes'])}.",
             f"- Combinations computed: {len(rows)} ({sum(1 for r in rows if not r.get('ok'))} failed).",
             f"- Reviewed skills: {len(reviews)}.", ""]
    # anomalies: what a reviewer should look at first
    anomalies = []
    for skill, group in by_skill.items():
        values = sorted(damage(r) for r in group)
        median = statistics.median(values) if values else 0
        for r in group:
            d = damage(r)
            if not r.get("ok"):
                anomalies.append((skill, r["ascendancy"], "failed: " + str(r.get("error"))[:120]))
            elif median > 0 and d > 3 * median:
                anomalies.append((skill, r["ascendancy"], f"{d:,.0f} DPS, {d / median:.1f} times the median of the skill"))
            elif r.get("warnings"):
                anomalies.append((skill, r["ascendancy"], "warnings: " + "; ".join(r["warnings"])[:160]))
    zero = [s for s in skills if s["damage"] <= 0 and s["skill"] not in reviews]
    lines += [f"## Anomalies ({len(anomalies)})", ""]
    lines += [f"- {s} + {a}: {why}" for s, a, why in anomalies[:60]]
    if len(anomalies) > 60:
        lines.append(f"- ... {len(anomalies) - 60} more in atlas_anomalie.csv")
    lines += ["", f"## Skills at zero damage, not yet reviewed ({len(zero)})", "",
              ", ".join(s["skill"] for s in zero), ""]
    best = sorted(((max(group, key=damage), group) for group in by_skill.values()), key=lambda x: -damage(x[0]))
    lines += ["## Best ascendancy per skill (first 40 by damage)", "",
              "| Skill | Best ascendancy | DPS | EHP | Second | Gap |", "|---|---|---:|---:|---|---:|"]
    for top, group in best[:40]:
        ranked = sorted(group, key=damage, reverse=True)
        second = ranked[1] if len(ranked) > 1 else None
        gap = f"{damage(top) / damage(second):.2f}x" if second and damage(second) > 0 else "-"
        lines.append(f"| {top['skill']} | {top['ascendancy']} | {damage(top):,.0f} | "
                     f"{(top['stats'] or {}).get('TotalEHP', 0):,.0f} | {second['ascendancy'] if second else '-'} | {gap} |")
    write("atlas_panoramica.md", "\n".join(lines) + "\n")
    with (WORK / "atlas_anomalie.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["skill", "ascendancy", "reason"])
        w.writerows(anomalies)
    with (WORK / "atlas_abilita.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["skill", "gear", "weapon", "tags", "damage_screen", "combinations", "reviewed"])
        for s in skills:
            w.writerow([s["skill"], s["gear"], s.get("weapon") or "", s.get("tags") or "", round(s["damage"], 1),
                        len(by_skill.get(s["skill"], [])), "yes" if s["skill"] in reviews else ""])
    print("\n".join(lines[:8 + min(len(anomalies), 20)]))
    print(f"\nSaved atlas_panoramica.md, atlas_anomalie.csv ({len(anomalies)} rows), atlas_abilita.csv ({len(skills)} rows).")


def rank_rows(rows, title, key_name, filename):
    rows = sorted(rows, key=damage, reverse=True)
    top = damage(rows[0]) if rows else 0
    lines = [f"# {title}", "", f"| # | {key_name} | DPS | % of best | EHP | Life | ES | Supports | Key notables |",
             "|---:|---|---:|---:|---:|---:|---:|---|---|"]
    for i, r in enumerate(rows, 1):
        s = r.get("stats") or {}
        lines.append(f"| {i} | {r[key_name.lower()]} | {damage(r):,.0f} | {100 * damage(r) / top if top else 0:.0f}% | "
                     f"{s.get('TotalEHP', 0):,.0f} | {s.get('Life', 0):,.0f} | {s.get('EnergyShield', 0):,.0f} | "
                     f"{', '.join(r.get('supports') or [])} | {', '.join((r.get('notables') or [])[:6])} |")
    write(filename + ".md", "\n".join(lines) + "\n")
    with (WORK / (filename + ".csv")).open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["rank", key_name.lower(), *STAT_KEYS, "supports", "notables"])
        for i, r in enumerate(rows, 1):
            s = r.get("stats") or {}
            w.writerow([i, r[key_name.lower()], *[round(s.get(k, 0) or 0, 1) for k in STAT_KEYS],
                        "; ".join(r.get("supports") or []), "; ".join(r.get("notables") or [])])
    print("\n".join(lines[:14]))
    print(f"\nSaved {filename}.md and {filename}.csv ({len(rows)} rows).")


def skill_command(req):
    skill, _ = find_skill(req.get("skill"))
    rows = [r for r in load_atlas() if r["skill"] == skill["skill"]]
    if not rows:
        raise Refused(f"{skill['skill']} has no computed combination yet")
    rank_rows(rows, f"{skill['skill']}: ascendancies ranked (gear: {skill['gear']})", "Ascendancy",
              "atlas_abilita_" + skill["skill"].replace(" ", "_").replace("'", ""))


def ascendancy_command(req):
    name = req.get("ascendancy")
    rows = [r for r in load_atlas() if r["ascendancy"] == name]
    if not rows:
        raise Refused(f"no computed combination for ascendancy {name!r}")
    rank_rows(rows, f"{name}: skills ranked", "Skill", "atlas_ascendenza_" + name.replace(" ", "_"))


def poeplanner_notes(row):
    """Short notes for the poeplanner link: the link holds only the passive tree, so the skill and supports go here."""
    s = row.get("stats") or {}
    return (f"Atlante PoE2: {row['ascendancy']} ({row['class']}) + {row['skill']}\n"
            f"{round(damage(row)):,} DPS, EHP {round(s.get('TotalEHP', 0)):,} secondo Path of Building, livello {row['level']}, "
            f"equipaggiamento di riferimento {row['gear']}.\n"
            f"Supporti: {', '.join(row.get('supports') or []) or '-'}\n"
            "Il link contiene solo l'albero passivo e l'ascendenza; gemme ed equipaggiamento sono nel codice di Path of Building.")


def build_command(req):
    skill, _ = find_skill(req.get("skill"))
    ascendancy = req.get("ascendancy")
    row = next((r for r in load_atlas() if r["skill"] == skill["skill"] and r["ascendancy"] == ascendancy), None)
    if not row:
        raise Refused(f"{ascendancy} + {skill['skill']} is not in the Atlas")
    name = build_name(ascendancy, skill["skill"]) + suffix()
    xml_path = builds_dir() / f"{build_name(ascendancy, skill['skill'])}.xml"
    xml = xml_path.read_text(encoding="utf-8") if xml_path.exists() else ""
    s = row.get("stats") or {}
    lines = [f"# {ascendancy} ({row['class']}) + {skill['skill']}", "",
             f"Level {row['level']}, reference gear `{row['gear']}`. Computed by Path of Building; the game may differ.", "",
             "| Stat | Value |", "|---|---:|"]
    lines += [f"| {k} | {s[k]:,.1f} |" for k in STAT_KEYS + ["FireResist", "ColdResist", "LightningResist",
                                                               "ChaosResist", "Str", "Dex", "Int"] if k in s]
    lines += ["", "**Supports:** " + ", ".join(row.get("supports") or []),
              "", "**Notables and keystones:** " + ", ".join(row.get("notables") or []),
              "", f"**Passive points:** {(row.get('points') or {}).get('used')} of {(row.get('points') or {}).get('budget')}, "
                  f"ascendancy {(row.get('points') or {}).get('ascendancy')} of 8"]
    if row.get("warnings"):
        lines += ["", "**Warnings:** " + "; ".join(row["warnings"])]
    if xml:
        code = pob_code(xml)
        write(name + ".xml", xml)
        write(name + "_pob.txt", code + "\n")
        lines += ["", f"Path of Building import code: `{name}_pob.txt` ({len(code)} characters); XML: `{name}.xml`."]
        link = poeplanner_url(xml, ascendancy, poeplanner_notes(row))
        if link:
            write(name + "_poeplanner.txt", link + "\n")
            lines += ["", f"Passive tree on poeplanner.com (tree and ascendancy only): {link}"]
    write(name + ".md", "\n".join(lines) + "\n")
    print("\n".join(lines))


def engine_command(op, req):
    if op == "search_tree":
        ascendancy = req.get("ascendancy") or ""
        request = {"op": op, "class": class_of(ascendancy, load_catalogue()) if ascendancy else req.get("class"),
                   "ascendancy": ascendancy, "query": req.get("query", ""), "limit": int(req.get("limit") or 30)}
    else:
        request = build_request(op, req)
    answer = engine([request])[0]
    if not answer.get("ok"):
        raise Refused("Path of Building: " + str(answer.get("error")))
    xml = answer.pop("xml", None)
    if xml:
        name = "prova_" + build_name(request["ascendancy"] or request["class"], request.get("skill", ""))
        write(name + ".xml", xml)
        write(name + "_pob.txt", pob_code(xml) + "\n")
        answer["saved"] = [name + ".xml", name + "_pob.txt"]
    if op != "search_tree":
        answer.pop("nodes", None)   # the allocated node ids: long and of no use to read
    print(json.dumps(answer, ensure_ascii=False, indent=1)[:12000])


GEAR_PROFILES = ("bow", "caster", "crossbow", "dagger", "mace", "minion", "quarterstaff", "shield_mace", "spear",
                 "sword", "talisman", "trap")


def review_command(req):
    skill, _ = find_skill(req.get("skill"))
    status = req.get("status")
    if status not in ("ok", "fixed", "excluded", "doubtful"):
        raise Refused('status must be "ok", "fixed", "excluded" or "doubtful"')
    note = str(req.get("note") or "").strip()
    if not note or len(note) > 1500:
        raise Refused("note is required, at most 1500 characters: what you checked and why")
    entry = {"status": status, "note": note}
    for key in ("active_skill", "skill_part", "stages"):
        if req.get(key) is not None:
            entry[key] = int(req[key])
    if req.get("extra_skills"):
        entry["extra_skills"] = [str(s) for s in req["extra_skills"]][:3]
    if req.get("config"):
        entry["config"] = {str(k): v for k, v in dict(req["config"]).items()}
    if req.get("gear"):   # a gear profile other than the skill's own (e.g. shield_mace for a shield skill)
        if str(req["gear"]) not in GEAR_PROFILES:
            raise Refused("gear must be one of: " + ", ".join(GEAR_PROFILES))
        entry["gear"] = str(req["gear"])
    if req.get("combo"):   # the traps a meta trap (Weaver's Trap) throws together: their damage is added up
        names = [find_skill(s)[0]["skill"] for s in list(req["combo"])][:5]
        entry["combo"] = names
    if status == "fixed":   # a fix must make the skill deal damage, checked here
        check = engine([build_request("eval", {"skill": skill["skill"], **entry})])[0]
        if not check.get("ok") or damage({"ok": True, "stats": check.get("stats")}) <= 0:
            raise Refused("with these settings the skill still deals no damage: "
                          + str(check.get("error") or (check.get("warnings") or ["no damage"])))
        entry["checked_damage"] = round(check["stats"]["Damage"], 1)
    reviews = load_reviews()
    reviews[skill["skill"]] = entry
    (DATA / "reviews.json").write_text(json.dumps(reviews, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"Recorded review of {skill['skill']}: {json.dumps(entry, ensure_ascii=False)}. "
          "Fixed skills are recomputed at the next Atlas run.")


# Damage types: the share of each in a build (stats Share<Type>, percent) and the skill tags of the gems.
DAMAGE_TYPES = ["Physical", "Fire", "Cold", "Lightning", "Chaos"]
TYPE_GROUPS = {"Elemental": ["Fire", "Cold", "Lightning"]}


def type_share(row, kind):
    """The share (percent) of a damage type, or of a group such as Elemental, in a computed build; None if unknown."""
    stats = row.get("stats") or {}
    kinds = TYPE_GROUPS.get(kind, [kind])
    if not any(f"Share{k}" in stats for k in kinds):
        return None
    return sum(stats.get(f"Share{k}", 0) or 0 for k in kinds)


def skill_tags(catalogue):
    return {s["skill"]: {t.strip().lower() for t in (s.get("tags") or "").split(",") if t.strip()} for s in catalogue["skills"]}


def best_command(req):
    """The best builds with filters: tag (skill gem tag, e.g. Cold; Elemental = Fire, Cold or Lightning), damage_type
    with min_share (the build deals at least that share of the type), ascendancy, skill; ranked by DPS."""
    valid = DAMAGE_TYPES + list(TYPE_GROUPS)
    kind = req.get("damage_type")
    if kind is not None and kind not in valid:
        raise Refused("damage_type must be one of: " + ", ".join(valid))
    min_share = float(req.get("min_share", 50))
    if not 0 <= min_share <= 100:
        raise Refused("min_share is a percent, 0 to 100")
    tag = (req.get("tag") or "").strip().lower()
    tags = skill_tags(load_catalogue())
    wanted_tags = {k.lower() for k in TYPE_GROUPS.get(req.get("tag") or "", [])} or ({tag} if tag else set())
    rows, unknown = [], 0
    for r in load_atlas():
        if not r.get("ok") or damage(r) <= 0:
            continue
        if req.get("ascendancy") and r["ascendancy"] != req["ascendancy"]:
            continue
        if req.get("skill") and r["skill"] != find_skill(req["skill"])[0]["skill"]:
            continue
        if wanted_tags and not (wanted_tags & tags.get(r["skill"], set())):
            continue
        if kind:
            share = type_share(r, kind)
            if share is None:
                unknown += 1
                continue
            if share < min_share:
                continue
        rows.append(r)
    rows.sort(key=damage, reverse=True)
    rows = rows[: int(req.get("limit") or 30)]
    label = " ".join(x for x in [f"tag {req['tag']}" if req.get("tag") else "",
                                  f"{kind} >= {min_share:g}%" if kind else "",
                                  req.get("ascendancy") or "", req.get("skill") or ""] if x) or "all"
    lines = [f"# Best builds: {label} ({POINTS} points" + (f", optimised for {OPTIMIZED_FOR} damage" if OPTIMIZED_FOR else "") + ")", "",
             "| # | Ascendancy | Skill | DPS | " + " | ".join(DAMAGE_TYPES) + " | Supports |",
             "|---:|---|---|---:|" + "---:|" * len(DAMAGE_TYPES) + "---|"]
    for i, r in enumerate(rows, 1):
        shares = " | ".join(f"{type_share(r, k):.0f}%" if type_share(r, k) is not None else "?" for k in DAMAGE_TYPES)
        lines.append(f"| {i} | {r['ascendancy']} | {r['skill']} | {damage(r):,.0f} | {shares} | {', '.join(r.get('supports') or [])} |")
    if unknown:
        lines += ["", f"{unknown} builds have no damage breakdown yet (computed before it existed) and are left out."]
    name = "atlas_migliori_" + "_".join(x.replace(" ", "") for x in label.split()).replace("%", "").replace(">=", "min") + suffix()
    write(name + ".md", "\n".join(lines) + "\n")
    print("\n".join(lines))
    print(f"\nSaved {name}.md ({len(rows)} rows).")


def export_command(req):
    """Data of the web page (WebAddons/atlante): one file per class in the data folder, under 1 MiB each."""
    reviews = load_reviews()
    catalogue = load_catalogue()
    web = DATA / "web"
    web.mkdir(exist_ok=True)
    for old in list(web.glob("atlas_*.json")) + list(web.glob("punti*_*.json")):
        old.unlink()
    sets = []
    for points, kind in atlas_sets() or [(REFERENCE_POINTS, "")]:
        count = export_points(points, web, kind)
        sets.append({"points": points, "level": points - QUEST_POINTS, "combinations": count, "optimized_for": kind})
    meta = {"classes": catalogue["classes"],
            "skills": [{"s": s["skill"], "g": s["gear"], "t": s.get("tags") or "", "d": s["damage"]} for s in catalogue["skills"]],
            "reviews": reviews, "combinations": sets[0]["combinations"], "points": sets}
    (web / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("Updated the web page data: " + ", ".join(f"{s['combinations']} combinations with {s['points']} points"
                                                      + (f" optimised for {s['optimized_for']}" if s["optimized_for"] else "")
                                                      for s in sets) + f"; {len(reviews)} reviews.")


LINK_ALL = 1500


def export_points(points, web, kind=""):
    """The page data of one Atlas: atlas_<class>.json (reference), punti<points>_<class>.json (other points) or
    punti<points>-<type>_<class>.json (optimised for a damage type)."""
    rows = load_atlas(points, kind)
    # poeplanner links: for every combination while the Atlas has up to LINK_ALL of them (a click on the grid of the page
    # opens any build); for a larger Atlas only where the page lists builds, the 3 best ascendancies of each skill and
    # the 10 skills in which each ascendancy does best, since a link for each of thousands of combinations would take
    # the page data past the add-on limit (6 MiB). The build command writes the link of any combination.
    by_skill = {}
    for r in rows:
        if r.get("ok"):
            by_skill.setdefault(r["skill"], []).append(r)
    linked, share = set(), {}
    for skill, items in by_skill.items():
        items.sort(key=damage, reverse=True)
        best = damage(items[0]) or 1
        for i, r in enumerate(items):
            share[(r["ascendancy"], skill)] = damage(r) / best
            if i < 3:
                linked.add((r["ascendancy"], skill))
    by_asc = {}
    for key, value in share.items():
        by_asc.setdefault(key[0], []).append((value, key))
    for items in by_asc.values():
        linked.update(key for _, key in sorted(items, reverse=True)[:10])
    if len(rows) <= LINK_ALL:
        linked.update((r["ascendancy"], r["skill"]) for r in rows if r.get("ok"))
    classes = {}
    for r in rows:
        s = r.get("stats") or {}
        xml_path = builds_dir(points, kind) / f"{build_name(r['ascendancy'], r['skill'])}.xml"
        link = poeplanner_url(xml_path.read_text(encoding="utf-8"), r["ascendancy"],
                              f"{r['ascendancy']} + {r['skill']}: {round(damage(r)):,} DPS (Atlante PoE2, Path of Building)") \
            if (r["ascendancy"], r["skill"]) in linked and xml_path.exists() else ""
        classes.setdefault(r["class"], []).append({
            # d: the DPS ranked by (in an Atlas optimised for a damage type, that type's DPS); dd: the total DPS
            "a": r["ascendancy"], "s": r["skill"], "g": r["gear"], "d": round(damage(r)), "dd": round(s.get("Damage", 0) or 0),
            "e": round(s.get("TotalEHP", 0)),
            "l": round(s.get("Life", 0)), "es": round(s.get("EnergyShield", 0)), "sp": r.get("supports") or [],
            "n": r.get("notables") or [], "w": len(r.get("warnings") or []), "ok": bool(r.get("ok")), "pp": link,
            # damage shares in percent: Physical, Fire, Cold, Lightning, Chaos (absent for rows computed before)
            "dt": [round(s[f"Share{k}"]) for k in DAMAGE_TYPES] if all(f"Share{k}" in s for k in DAMAGE_TYPES) else None})
    prefix = "atlas_" if points == REFERENCE_POINTS and not kind else f"punti{points}" + (f"-{kind.lower()}" if kind else "") + "_"
    for name, items in classes.items():
        (web / f"{prefix}{name}.json").write_text(json.dumps({"class": name, "points": points, "optimized_for": kind, "rows": items},
                                                             ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return len(rows)


def compute_command(req):
    """The Atlas computation (atlas_run.py), started as a long run from the web page: no model, hours of CPU."""
    if not os.environ.get("ASM_RUN_ID"):
        raise Refused("compute runs only as a long run started by the user from the Atlas web page, not with run_tool")
    sys.path.insert(0, str(HERE))
    import atlas_run
    jobs = int(req.get("jobs") or 6)
    if not 1 <= jobs <= 8:
        raise Refused("jobs must be from 1 to 8")
    argv = ["optimize", "--pob", str(POB), "--out", str(DATA), "--tool", str(HERE), "--jobs", str(jobs)]
    if req.get("class"):
        argv += ["--class", str(req["class"])]
    if req.get("ascendancy"):
        argv += ["--asc", str(req["ascendancy"])]
    if req.get("gear"):
        argv += ["--gear", str(req["gear"])]
    if req.get("tag"):
        argv += ["--tag", str(req["tag"])]
    if req.get("skill"):
        argv += ["--skills", str(req["skill"])]
    if req.get("redo"):
        argv.append("--redo")
    if req.get("force"):   # the chosen combinations again, even if computed (e.g. after a change of the engine)
        argv.append("--force")
    argv += ["--points", str(POINTS)]
    if OPTIMIZED_FOR:
        argv += ["--damage-type", OPTIMIZED_FOR]
    try:
        atlas_run.optimize(atlas_run.arguments(argv))
    except SystemExit as stop:   # the runner refuses an unknown class or ascendancy with a message
        if stop.code not in (None, 0):
            raise Refused(str(stop.code))


COMMANDS = {
    "overview": overview, "skill": skill_command, "ascendancy": ascendancy_command, "build": build_command,
    "eval": lambda r: engine_command("eval", r), "optimize": lambda r: engine_command("optimize", r),
    "skill_info": lambda r: engine_command("skill_info", r), "search_tree": lambda r: engine_command("search_tree", r),
    "review": review_command, "export": export_command, "compute": compute_command, "best": best_command,
}


def main():
    try:
        req = json.loads(sys.stdin.read() or "{}")
        if not isinstance(req, dict) or req.get("command") not in COMMANDS:
            raise Refused("command must be one of: " + ", ".join(COMMANDS))
        global POINTS
        if req.get("points") not in (None, ""):
            points = req["points"]
            if not isinstance(points, int) or not 1 + QUEST_POINTS <= points <= 100 + QUEST_POINTS:
                raise Refused(f"points: passive points from {1 + QUEST_POINTS} to {100 + QUEST_POINTS} (level 1 to 100)")
            POINTS = points
        global OPTIMIZED_FOR
        if req.get("optimized_for") not in (None, ""):
            if req["optimized_for"] not in OPTIMIZED_TYPES:
                raise Refused("optimized_for: one of " + ", ".join(OPTIMIZED_TYPES) + ", or empty for the total DPS")
            OPTIMIZED_FOR = req["optimized_for"]
        COMMANDS[req["command"]](req)
    except Refused as error:
        print("Refused: " + str(error))
        sys.exit(3)
    except subprocess.TimeoutExpired:
        print("Refused: Path of Building took more than 110 seconds; try eval instead of optimize")
        sys.exit(3)


if __name__ == "__main__":
    main()
