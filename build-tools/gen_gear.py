"""Writes gear_profiles.lua: the reference gear of the Atlas, the same budget for every combination.

Rules, so the choice is not hand-picked per build:
- weapons: for each weapon type, the endgame base (level >= 75) with only physical damage and the highest physical
  damage per second; one-handed weapons carry the reference shield;
- no item has implicits ("Implicits: 0"): base implicits, granted skills included, are left out for every build alike;
  except trap weapons, whose implicits define how traps work (rearm): they keep them, without the granted skill;
- caster and minion skills: the highest wand, plus the highest focus;
- armour: the highest Armour/Evasion/Energy Shield base without implicit for helmet, gloves, boots and body armour,
  the same for every build; jewellery with implicits that do not change damage or defence;
- the same mods for every weapon of a kind (two-handed weapons get 1.5 times the added damage).
Usage: py -I gen_gear.py <Path of Building folder> <output file>
"""
import pathlib
import re
import sys

POB, OUT = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])


def bases(file):
    text = (POB / "Data" / "Bases" / file).read_text(encoding="utf-8")
    for key, body in re.findall(r'itemBases\["([^"]+)"\] = \{(.*?)\n\}', text, re.S):
        if "hidden = true" in body:
            continue
        get = lambda pattern: (m.group(1) if (m := re.search(pattern, body)) else None)
        weapon = {k: float(v) for k, v in re.findall(r"(\w+) = ([\d.]+)", get(r"weapon = \{(.*?)\}") or "")}
        yield {"key": key, "name": get(r'name = "([^"]+)"'), "type": get(r'type = "([^"]+)"'),
               "subType": get(r'subType = "([^"]+)"'), "level": int(get(r"level = (\d+)") or 0),
               "implicit": get(r'implicit = "([^"]+)"'), "weapon": weapon, "twohand": "twohand = true" in body}


def best_weapon(file, type_name):
    found = []
    for b in bases(file):
        w = b["weapon"]
        if type_name not in (b["type"], b["subType"]) or b["level"] < 75 or not w:
            continue
        if any(k.endswith("Min") and not k.startswith("Physical") for k in w):
            continue
        dps = (w.get("PhysicalMin", 0) + w.get("PhysicalMax", 0)) / 2 * w.get("AttackRateBase", 1)
        found.append((dps, b["level"], b["name"], b["twohand"]))
    if not found:
        raise SystemExit(f"no plain endgame base for {type_name}")
    found.sort()
    return found[-1][2], found[-1][3]


def best_armour(file):
    found = [(b["level"], b["name"]) for b in bases(file)
             if b["subType"] == "Armour/Evasion/Energy Shield" and not b["implicit"]]
    return max(found)[1]


def plain(file, name):
    for b in bases(file):
        if b["name"] == name:
            return name
    raise SystemExit(f"base {name} not found in {file}")


def item(title, base, mods, implicits=()):
    return ("Rarity: RARE\n" + title + "\n" + base + f"\nItem Level: 82\nImplicits: {len(implicits)}\n"
            + "".join(m + "\n" for m in list(implicits) + list(mods)))


# Resistances: with the -50% penalty, each element reaches the 75% cap from the armour and jewellery alone (130%),
# so one-handed and two-handed builds are capped alike; the shield and the focus add only life.
ARMOUR = {
    "Helmet": item("Atlas Helmet", best_armour("helmet.lua"),
                   ["+90 to maximum Life", "+45% to Fire Resistance", "+45% to Cold Resistance"]),
    "Body Armour": item("Atlas Body", best_armour("body.lua"),
                        ["+120 to maximum Life", "+45% to Lightning Resistance", "+20% to Chaos Resistance"]),
    "Gloves": item("Atlas Gloves", best_armour("gloves.lua"),
                   ["+80 to maximum Life", "+45% to Lightning Resistance", "+45% to Fire Resistance"]),
    "Boots": item("Atlas Boots", best_armour("boots.lua"),
                  ["+80 to maximum Life", "+45% to Cold Resistance", "25% increased Movement Speed"]),
    "Belt": item("Atlas Belt", plain("belt.lua", "Heavy Belt"),
                 ["+90 to maximum Life", "+40% to Lightning Resistance", "+30 to Strength"]),
    "Amulet": item("Atlas Amulet", plain("amulet.lua", "Gold Amulet"),
                   ["+60 to maximum Life", "+30 to all Attributes"]),
    "Ring 1": item("Atlas Ring", plain("ring.lua", "Gold Ring"),
                   ["+60 to maximum Life", "+40% to Fire Resistance", "+30 to Dexterity"]),
    "Ring 2": item("Atlas Ring", plain("ring.lua", "Gold Ring"),
                   ["+60 to maximum Life", "+40% to Cold Resistance", "+30 to Intelligence"]),
}
# Every shield grants a skill (Raise Shield or Parry); the highest Armour shield is also an Armoured Shield.
SHIELD = item("Atlas Shield", max((b["level"], b["name"]) for b in bases("shield.lua") if b["subType"] == "Armour")[1],
              ["+80 to maximum Life"])

ATTACK_MODS = lambda two, levels: ["120% increased Physical Damage",
                                   ("Adds 38 to 68 Physical Damage" if two else "Adds 25 to 45 Physical Damage"),
                                   "12% increased Attack Speed", "+25% to Critical Damage Bonus"] + ([levels] if levels else [])
MELEE, PROJECTILE = "+2 to Level of all Melee Skills", "+2 to Level of all Projectile Skills"

WEAPONS = {  # profile: (base file, base type, levels mod)
    "bow": ("bow.lua", "Bow", PROJECTILE),
    "crossbow": ("crossbow.lua", "Crossbow", PROJECTILE),
    "spear": ("spear.lua", "Spear", MELEE),
    "quarterstaff": ("staff.lua", "Warstaff", MELEE),
    "sword": ("sword.lua", "Two Hand Sword", MELEE),
    "mace": ("mace.lua", "Two Hand Mace", MELEE),
    "dagger": ("dagger.lua", "Dagger", MELEE),
    "talisman": ("talisman.lua", "Talisman", MELEE),
    "shield_mace": ("mace.lua", "One Hand Mace", MELEE),
    # Trap weapons are two-handed attack weapons that throw the trap skills (they also grant Shrapnel Trap)
    "trap": ("traptool.lua", "Trap", None),
}

profiles = {"none": {}}
for profile, (file, type_name, levels) in WEAPONS.items():
    name, two = best_weapon(file, type_name)
    gear = dict(ARMOUR)
    implicits = ()
    if type_name == "Trap":   # e.g. Heavy Trap: "Trap Rearm time is 4 seconds", "Traps have 100% Surpassing Chance to Rearm"
        base = next(b for b in bases(file) if b["name"] == name)
        lines = (base["implicit"] or "").split(r"\n")   # the base file joins the lines with a literal \n
        implicits = [line for line in lines if line and not line.startswith("Grants Skill")]
    gear["Weapon 1"] = item("Atlas " + profile.replace("_", " ").title(), name, ATTACK_MODS(two, levels), implicits)
    if not two:
        gear["Weapon 2"] = SHIELD
    profiles[profile] = gear

wand = max((b["level"], b["name"]) for b in bases("wand.lua"))[1]   # its granted skill is an implicit, left out
focus = max((b["level"], b["name"]) for b in bases("focus.lua") if not b["implicit"])[1]
profiles["caster"] = dict(ARMOUR, **{
    "Weapon 1": item("Atlas Wand", wand, ["+3 to Level of all Spell Skills", "100% increased Spell Damage",
                                          "25% increased Cast Speed"]),
    "Weapon 2": item("Atlas Focus", focus, ["+60 to maximum Life", "60% increased Spell Damage"])})
profiles["minion"] = dict(ARMOUR, **{
    "Weapon 1": item("Atlas Wand", wand, ["+3 to Level of all Minion Skills", "Minions deal 100% increased Damage",
                                          "Minions have 15% increased Attack and Cast Speed"]),
    "Weapon 2": item("Atlas Focus", focus, ["+60 to maximum Life", "Minions deal 60% increased Damage"])})


def lua(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'


lines = ["-- Generated by gen_gear.py: reference gear of the Atlas. Do not edit by hand.", "return {"]
for profile in sorted(profiles):
    lines.append(f"\t[{lua(profile)}] = {{")
    for slot in sorted(profiles[profile]):
        lines.append(f"\t\t[{lua(slot)}] = {lua(profiles[profile][slot])},")
    lines.append("\t},")
lines.append("}")
OUT.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
for profile in sorted(profiles):
    weapon = profiles[profile].get("Weapon 1", "").split("\n")[2:3]
    print(profile, weapon)
