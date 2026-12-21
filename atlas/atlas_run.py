"""Runs the Atlas: every damaging skill with every ascendancy, optimised by atlas_engine.lua with the reference gear.

  py -I atlas_run.py screen   --pob <PoB folder> --out <folder>             skills that deal damage, with their gear
  py -I atlas_run.py optimize --pob <PoB folder> --out <folder> [--jobs 6] [--limit N] [--skills a,b]
                              [--class Sorceress] [--asc Stormweaver] [--dry-run]

Results go to <out>/atlas.jsonl, one line per combination; combinations already there are skipped, so a run can be
stopped and resumed. No network, no model: only Path of Building on this machine.
"""
import argparse
import json
import os
import pathlib
import queue
import subprocess
import sys
import threading
import time

HERE = pathlib.Path(__file__).resolve().parent
# Inside the private tool the engine files are in engine/; in the development folder they sit beside this script.
ENGINE = HERE / "engine" if (HERE / "engine" / "atlas_engine.lua").exists() else HERE

WEAPON_GEAR = {"Bow": "bow", "Crossbow": "crossbow", "Spear": "spear", "Quarterstaff": "quarterstaff",
               "One Hand Sword": "sword", "Two Hand Sword": "sword", "One Hand Mace": "mace", "Two Hand Mace": "mace",
               "Dagger": "dagger", "Talisman": "talisman", "Armoured Shield": "shield_mace",
               "Any Martial Weapon": "mace"}


def gear_for(skill):
    """The reference gear of a skill: the first weapon it accepts, else minion or caster gear."""
    weapon = skill.get("weapon") or ""
    if "trap" in {x.strip().lower() for x in (skill.get("tags") or "").split(",")}:
        return "trap"  # trap skills are thrown with a Trap weapon, which Path of Building does not list as a requirement
    for part in [w.strip() for w in weapon.split(",") if w.strip()]:
        if part in WEAPON_GEAR:
            return WEAPON_GEAR[part]
    tags = (skill.get("tags") or "").lower()
    if "minion" in tags:
        return "minion"
    if "attack" in tags:
        return "mace"
    return "caster"


class Engine:
    """One atlas_engine.lua process: one JSON request per line, one answer per line."""

    def __init__(self, pob, user):
        env = dict(os.environ, POB_USER_PATH=str(user), PATH=str(pob) + os.pathsep + os.environ.get("PATH", ""))
        self.process = subprocess.Popen([str(ENGINE / "luahost.exe"), str(ENGINE / "atlas_engine.lua"), str(ENGINE)],
                                        cwd=pob, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=subprocess.DEVNULL, text=True, encoding="utf-8", bufsize=1)

    def ask(self, request):
        self.process.stdin.write(json.dumps(request) + "\n")
        self.process.stdin.flush()
        line = self.process.stdout.readline()
        if not line:
            raise RuntimeError("the engine stopped")
        return json.loads(line)

    def close(self):
        try:
            self.process.stdin.close()
            self.process.wait(30)
        except Exception:  # a dead pipe or an engine that does not end
            self.process.kill()


def screen(args):
    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    engine = Engine(args.pob, out)
    skills = engine.ask({"op": "skills"})["skills"]
    classes = engine.ask({"op": "classes"})["classes"]
    rows = []
    for skill in skills:
        gear = gear_for(skill)
        answer = engine.ask({"op": "eval", "class": "Warrior", "level": 90, "skill": skill["name"], "gear": gear})
        if answer.get("ok") and answer.get("minion") and gear != "minion":   # a minion skill whose tags do not say so
            gear = "minion"
            answer = engine.ask({"op": "eval", "class": "Warrior", "level": 90, "skill": skill["name"], "gear": gear})
        damage = answer.get("stats", {}).get("Damage", 0) if answer.get("ok") else 0
        rows.append({"skill": skill["name"], "gear": gear, "tags": skill.get("tags"), "weapon": skill.get("weapon"),
                     "damage": damage, "error": None if answer.get("ok") else answer.get("error")})
    engine.close()
    (out / "skills.json").write_text(json.dumps({"classes": classes, "skills": rows}, indent=1, ensure_ascii=False),
                                     encoding="utf-8")
    damaging = [r for r in rows if r["damage"] > 0]
    print(f"{len(rows)} skills, {len(damaging)} deal damage; "
          f"{sum(len(c['ascendancies']) for c in classes)} ascendancies; written {out / 'skills.json'}")


def optimize(args):
    out = pathlib.Path(args.out)
    catalogue = json.loads((out / "skills.json").read_text(encoding="utf-8"))
    # Reviews (written by the reviewers through the atlas tool): "fixed" brings a skill in with its settings,
    # "excluded" takes it out; --redo recomputes the reviewed skills.
    reviews_path = out / "reviews.json"
    reviews = json.loads(reviews_path.read_text(encoding="utf-8")) if reviews_path.exists() else {}
    skills = [dict(s, review=reviews.get(s["skill"], {})) for s in catalogue["skills"]
              if reviews.get(s["skill"], {}).get("status") != "excluded"
              and (s["damage"] > 0 or reviews.get(s["skill"], {}).get("status") == "fixed")]
    if args.skills:
        wanted = set(args.skills.split(","))
        skills = [s for s in skills if s["skill"] in wanted]
    if args.gear:  # only skills computed with this reference gear, e.g. dagger, bow, talisman
        skills = [s for s in skills if s["gear"] == args.gear]
        if not skills:
            sys.exit(f"no damage skill uses the gear {args.gear}")
    if args.tag:  # only skills with this Path of Building tag, e.g. Trap, Wyvern, Fire
        tag = args.tag.strip().lower()
        skills = [s for s in skills if tag in {x.strip().lower() for x in (s.get("tags") or "").split(",")}]
        if not skills:
            sys.exit(f"no damage skill has the tag {args.tag}")
    # --class and --asc restrict the run (names separated by commas, case ignored); an unknown name is an error.
    pick = lambda text: {x.strip().lower() for x in text.split(",") if x.strip()}
    classes, ascs = pick(args.class_), pick(args.asc)
    known_classes = {c["name"].lower() for c in catalogue["classes"]}
    known_ascs = {a.lower() for c in catalogue["classes"] for a in c["ascendancies"]}
    unknown = sorted((classes - known_classes) | (ascs - known_ascs))
    if unknown:
        sys.exit("unknown class or ascendancy: " + ", ".join(unknown) + "\nknown: " +
                 "; ".join(f"{c['name']} ({', '.join(c['ascendancies'])})" for c in catalogue["classes"]))
    combos = [(c["name"], a, s) for s in skills for c in catalogue["classes"] for a in c["ascendancies"]
              if (not classes or c["name"].lower() in classes) and (not ascs or a.lower() in ascs)]
    if not combos:
        sys.exit("no combination: the ascendancy does not belong to the class chosen")
    # an Atlas of its own for every number of passive points and every damage type optimised for
    suffix = points_suffix(args.level + QUEST_POINTS) + type_suffix(args.damage_type)
    results = out / f"atlas{suffix}.jsonl"
    builds = out / f"builds{suffix}"
    done = set()
    if results.exists():
        for line in results.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            if row.get("ok"):  # failed combinations are computed again
                done.add((row["ascendancy"], row["skill"]))
    redo = {s["skill"] for s in skills if s["review"].get("status") == "fixed"} if args.redo else set()
    todo = [c for c in combos if args.force or (c[1], c[2]["skill"]) not in done or c[2]["skill"] in redo][: args.limit or None]
    print(f"{len(combos)} combinations, {len(done)} already done, {len(todo)} to run with {args.jobs} engines", flush=True)
    progress_path = out / "progress.json"

    def export_web():
        """The web page data, as the atlas tool's export command writes it: every 25 combinations and at the end."""
        tool = pathlib.Path(args.tool) / "atlas.py" if args.tool else None
        if tool and tool.exists():
            subprocess.run([sys.executable, "-I", str(tool)], input='{"command": "export"}', text=True,
                           env=dict(os.environ, ASM_PRIVATE_DIR=str(out)), cwd=out, check=False,
                           stdout=subprocess.DEVNULL)
    filters = {"class": args.class_, "ascendancy": args.asc, "tag": args.tag, "gear": args.gear, "skills": args.skills, "jobs": args.jobs,
               "points": args.level + QUEST_POINTS, "damage_type": args.damage_type}

    def progress(state, done_now, last=""):
        """progress.json, read by the web page: state, combinations done and to do, estimated minutes left."""
        elapsed = time.time() - started
        left = (elapsed / done_now * (len(todo) - done_now) / 60) if done_now else None
        data = {"state": state, "done": done_now, "total": len(todo), "combinations": len(combos),
                "already_done": len(done), "filters": filters, "started": started_iso, "elapsed_min": round(elapsed / 60, 1),
                "minutes_left": round(left, 1) if left is not None else None, "last": last,
                "updated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        tmp = progress_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, progress_path)
    if args.dry_run:
        for class_name, ascendancy in sorted({(c[0], c[1]) for c in todo}):
            print(f"  {class_name} / {ascendancy}: {sum(1 for c in todo if c[1] == ascendancy)} skills")
        return
    work = queue.Queue()
    for c in todo:
        work.put(c)
    lock = threading.Lock()
    started = time.time()
    started_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    count = [0]
    progress("running", 0)

    def worker(index):
        user = out / "engines" / str(index)
        user.mkdir(parents=True, exist_ok=True)
        # A new engine for every combination: an engine that has built one combination gives a slightly different
        # result for the next one (Path of Building keeps some state), and memory starts again from zero.
        engine = None
        try:
            while True:
                try:
                    class_name, ascendancy, skill = work.get_nowait()
                except queue.Empty:
                    return
                request = {"op": "optimize", "class": class_name, "ascendancy": ascendancy, "level": args.level,
                           "skill": skill["skill"], "gear": skill["gear"],
                           "objective": {"dps": 1, "ehp": args.ehp_weight}}
                if args.damage_type:   # the optimiser maximises the DPS of this damage type
                    request["objective"]["damage_type"] = args.damage_type
                for key in ("active_skill", "skill_part", "stages", "extra_skills", "combo", "config", "gear"):
                    if skill["review"].get(key) not in (None, [], {}):
                        request[key] = skill["review"][key]
                answer = None
                for attempt in range(2):  # an engine that dies (out of memory, crash) gets one more try with a new one
                    try:
                        engine = Engine(args.pob, user)
                        answer = engine.ask(request)
                    except Exception as error:
                        answer = {"ok": False, "error": f"engine: {error}"}
                    finally:
                        if engine:
                            engine.close()
                            engine = None
                    if not str(answer.get("error") or "").startswith("engine:"):
                        break
                row = {"class": class_name, "ascendancy": ascendancy, "skill": skill["skill"], "gear": request["gear"],
                       "level": args.level, "ok": answer.get("ok"), "error": answer.get("error"),
                       "damage_type": args.damage_type or None,
                       "stats": answer.get("stats"), "supports": answer.get("supports"),
                       "notables": answer.get("notables"), "nodes": answer.get("nodes"),
                       "attributes": answer.get("attributes"), "combo": answer.get("combo"),
                       "points": answer.get("points"), "warnings": answer.get("warnings"),
                       "seconds": answer.get("seconds")}
                builds.mkdir(exist_ok=True)
                if answer.get("xml"):
                    name = f"{ascendancy}__{skill['skill']}".replace(" ", "_").replace("'", "")
                    (builds / f"{name}.xml").write_text(answer["xml"], encoding="utf-8")
                with lock:
                    with results.open("a", encoding="utf-8") as f:
                        f.write(json.dumps(row, ensure_ascii=False) + "\n")
                    count[0] += 1
                    progress("running", count[0], f"{ascendancy} + {skill['skill']}")
                    if count[0] % 25 == 0:
                        export_web()
                    rate = (time.time() - started) / count[0]
                    print(f"[{count[0]}/{len(todo)}] {ascendancy} + {skill['skill']}: "
                          f"{round((answer.get('stats') or {}).get('Damage', 0))} DPS "
                          f"({answer.get('seconds', 0):.0f} s; about {rate * (len(todo) - count[0]) / 60:.0f} min left)",
                          flush=True)
        except Exception as error:  # never let a thread die silently: the others go on, the combination is retried next time
            print(f"worker {index} stopped: {error!r}", flush=True)
        finally:
            if engine:
                engine.close()

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(args.jobs)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    progress("finished" if count[0] == len(todo) else "stopped", count[0])
    export_web()


def arguments(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["screen", "optimize"])
    parser.add_argument("--pob", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--skills", default="")
    parser.add_argument("--gear", default="", help="only skills with this reference gear, e.g. dagger")
    parser.add_argument("--tag", default="", help="only skills with this tag, e.g. Trap or Wyvern")
    parser.add_argument("--class", dest="class_", default="", help="only these classes, e.g. Sorceress or Witch,Monk")
    parser.add_argument("--asc", default="", help="only these ascendancies, e.g. Stormweaver")
    parser.add_argument("--dry-run", action="store_true", help="show what would run, without computing")
    parser.add_argument("--level", type=int, default=90)
    parser.add_argument("--points", type=int, default=0,
                        help="passive points instead of the level: level = points - 23")
    parser.add_argument("--ehp-weight", type=float, default=0.5)
    parser.add_argument("--tool", default="", help="folder of the atlas tool, to update the web page data at the end")
    parser.add_argument("--redo", action="store_true", help="recompute the skills marked fixed by a review")
    parser.add_argument("--force", action="store_true", help="recompute the chosen combinations even if already computed")
    parser.add_argument("--damage-type", default="", choices=["", *DAMAGE_TYPES],
                        help="optimise the DPS of this damage type instead of the total (an Atlas of its own)")
    args = parser.parse_args(argv)
    if args.points:
        args.level = args.points - QUEST_POINTS
    if not 1 <= args.level <= 100:
        parser.error(f"passive points from {1 + QUEST_POINTS} to {100 + QUEST_POINTS} (level 1 to 100)")
    return args


# Passive points: one per level after the first plus 24 from the quests, so points = level + 23. The reference
# Atlas is level 90, 113 points (atlas.jsonl, builds/); another number of points has atlas_p<points>.jsonl, builds_p<points>/.
QUEST_POINTS = 23
REFERENCE_POINTS = 90 + QUEST_POINTS


def points_suffix(points):
    return "" if not points or points == REFERENCE_POINTS else f"_p{points}"


# Damage types the optimiser can aim at: an Atlas optimised for one of them is atlas[_p<points>]_<type>.jsonl, with its
# builds in builds[_p<points>]_<type>/ (for example atlas_cold.jsonl).
DAMAGE_TYPES = ["Physical", "Fire", "Cold", "Lightning", "Chaos", "Elemental"]


def type_suffix(kind):
    return f"_{kind.lower()}" if kind else ""


if __name__ == "__main__":
    args = arguments()
    {"screen": screen, "optimize": optimize}[args.command](args)
