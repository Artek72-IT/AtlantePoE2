-- Atlas engine: evaluates and optimises Path of Exile 2 builds with Path of Building, without its interface.
-- Usage (working directory = Path of Building folder):
--   luahost atlas_engine.lua <this folder>            JSON requests on stdin, one per line; one JSON answer per line
-- Requests: {"op":"eval", ...build} | {"op":"optimize", ...build, "objective":{...}} | {"op":"search_tree", ...}
--           {"op":"skills"} | {"op":"classes"}
-- A build: {"class","ascendancy","level","skill","supports":[...],"nodes":[ids],"gear":"<profile>"|[item texts]}
local DIR = arg[1]
dofile(DIR .. "/headless.lua")
local json = require("dkjson")
local GEAR = dofile(DIR .. "/gear_profiles.lua")

local build = pob.newBuild()
local data = build.data

-- Skill flags of the statistics sets that Path of Building ships with empty baseFlags (535 sets of 1.0 skills, among
-- them Fire Trap, Freezing Trap and Blade Vortex). It falls back only to hit and attack, so these skills had no Area,
-- Spell, Melee or Projectile flag and the passives for that damage did not count: "increased Area Damage" did nothing
-- for a trap's explosion. The flags are taken from the skill: area from the game's own "is_area_damage" statistic,
-- projectile from "base_is_projectile", spell from the Spell type (not for attacks), melee from the Melee type (only
-- for attacks). Sets that have flags are left as Path of Building gives them.
do
	local fixed = 0
	for _, effect in pairs(data.skills) do
		if not effect.support then
			local types = effect.skillTypes or {}
			for _, set in pairs(effect.statSets or {}) do
				if next(set.baseFlags or {}) == nil then
					local stats = {}
					for _, name in ipairs(set.stats or {}) do stats[name] = true end
					local flags = {}
					if stats.is_area_damage then flags.area = true end
					if stats.base_is_projectile then flags.projectile = true end
					if types[SkillType.Spell] and not types[SkillType.Attack] then flags.spell = true end
					if types[SkillType.Melee] and types[SkillType.Attack] then flags.melee = true end
					if next(flags) then set.baseFlags = flags; fixed = fixed + 1 end
				end
			end
		end
	end
	AtlasFlagFixes = fixed
end

-- Lines of the passive tree that Path of Building does not read: "Hazards/Traps have X% Surpassing Chance to Rearm",
-- taken as its hazard rearm chance (of the throw of a trap). The nodes are parsed again with these lines.
do
	local rearm = {}
	for _, value in ipairs({ 5, 10, 15, 20, 25, 30, 40, 50, 100 }) do   -- 100: the implicit of the Heavy Trap
		for word, skillType in pairs({ Hazards = SkillType.Hazard, Traps = SkillType.ThrowsTrap }) do
			local line = word .. " have " .. value .. "% Surpassing Chance to Rearm"
			modLib.parseModCache[line] = { { { name = "HazardRearmChance", type = "BASE", value = value, flags = 0,
				keywordFlags = 0, [1] = { type = "SkillType", skillType = skillType } } } }
			rearm[line] = true
		end
	end
	local tree = build.spec.tree
	for id, node in pairs(tree.nodes) do
		for _, line in ipairs(node.sd or {}) do
			if rearm[line] then
				tree:ProcessStats(node)
				if build.spec.nodes[id] and build.spec.nodes[id] ~= node then tree:ProcessStats(build.spec.nodes[id]) end
				break
			end
		end
	end
end

-- A trap is two skills: the throw (a Hazard, with the cooldown) and the hidden skill it triggers, which deals the damage.
-- Path of Building marks only the throw as a Hazard, so "Hazard Damage" does not reach the damage: the hidden skill of
-- every Hazard skill is marked as a Hazard too.
do
	local hazards = {}
	for _, effect in pairs(data.skills) do
		if not effect.hidden and effect.skillTypes and effect.skillTypes[SkillType.Hazard] then hazards[effect.name] = true end
	end
	for _, effect in pairs(data.skills) do
		if effect.hidden and effect.skillTypes and hazards[effect.name] then effect.skillTypes[SkillType.Hazard] = true end
	end
end

-- Helpers ------------------------------------------------------------------------------------------------------------
local function fail(msg) error({ message = msg }, 0) end

local function findClass(spec, className, ascendName)
	for id, class in pairs(spec.tree.classes) do
		if class.name == className then
			if not ascendName or ascendName == "" or ascendName == "None" then return id, 0 end
			for ascId, asc in pairs(class.classes) do
				if asc.name == ascendName then return id, ascId end
			end
			fail("unknown ascendancy " .. tostring(ascendName) .. " for " .. className)
		end
	end
	fail("unknown class " .. tostring(className))
end

local activeGems, supportGems = {}, {}
for id, gem in pairs(data.gems) do
	local tags = gem.tags or {}
	if tags.support then
		if not tags.lineage and gem.grantedEffect then supportGems[#supportGems + 1] = gem end
	elseif tags.grants_active_skill and gem.grantedEffect and (gem.Tier or 0) > 0 then
		activeGems[#activeGems + 1] = gem
	end
end
table.sort(activeGems, function(a, b) return a.name < b.name end)
table.sort(supportGems, function(a, b) return a.name < b.name end)

local function gemByName(name)
	for _, gem in pairs(data.gems) do if gem.name == name then return gem end end
	fail("unknown gem " .. tostring(name))
end

local function pointBudget(level)
	local quest = build.acts[build.maxActs].questPoints
	return math.min(level - 1 + quest, 99 + build.maxWeaponSets), 8
end

-- Build setup --------------------------------------------------------------------------------------------------------
local currentGear
local function equipGear(profile)
	local items = type(profile) == "table" and profile or GEAR[profile]
	if not items then fail("unknown gear profile " .. tostring(profile)) end
	local key = json.encode(items)
	if key == currentGear then return end
	for _, slot in pairs(build.itemsTab.slots) do if slot.selItemId ~= 0 then slot:SetSelItemId(0) end end
	for slotName, text in pairs(items) do
		local item = new("Item"):Item(text)
		if not item.base then fail("gear: base not recognised in " .. slotName) end
		for _, line in ipairs(item.explicitModLines) do
			if line.extra then fail("gear: mod not supported by Path of Building in " .. slotName .. ": " .. line.line) end
		end
		build.itemsTab:AddItem(item, true)
		local slot = build.itemsTab.slots[slotName]
		if not slot then fail("gear: unknown slot " .. slotName) end
		slot:SetSelItemId(item.id)
	end
	currentGear = key
end

-- The skill's choice of what to calculate: which active skill of the gem (a totem and the skill it uses) and which
-- part of it. Set by "active_skill" and "skill_part" in a request, kept for the supports tried afterwards.
local skillChoice = {}
local findTrap, throwOutput, setTrapFactor, setCombo, setTravelFactor   -- defined with recalc, below
local trap   -- nil: not looked at yet; false: the main skill is not the damage of a trap; table: { thrower = index }
-- Hazards triggered recently and in the past 8 seconds, set from the traps per second (see recalc)
local HAZARD_COUNTS = { multiplierHazardsTriggeredRecently = 4, multiplierHazardsTriggeredPast8s = 8 }

local function setSkill(skill, supports)
	trap = nil
	travel = nil
	local text = skill .. " 20/0 1\n"
	for _, s in ipairs(skillChoice.extra or {}) do text = text .. s .. " 20/0 1\n" end   -- skills used by a meta skill
	for _, s in ipairs(skillChoice.combo or {}) do text = text .. s .. " 20/0 1\n" end   -- traps thrown by a meta trap
	for _, s in ipairs(supports or {}) do text = text .. s .. " 1/0 1\n" end
	build.skillsTab.socketGroupList = {}
	local skillSet = build.skillsTab.skillSets[build.skillsTab.activeSkillSetId]
	if skillSet then skillSet.socketGroupList = build.skillsTab.socketGroupList end   -- saved with the build (XML)
	build.skillsTab:PasteSocketGroup(text)
	build.mainSocketGroup = 1
	local group = build.skillsTab.socketGroupList[1]
	if group then
		group.mainActiveSkill = skillChoice.active or 1
		group.mainActiveSkillCalcs = skillChoice.active or 1
		if group.gemList[1] then
			group.gemList[1].skillPart = skillChoice.part
			group.gemList[1].skillStageCount = skillChoice.stages
		end
	end
end

-- Path of Building's configuration options ("config": {var: value} in a request), reset at every request.
local configOptions = LoadModule("Modules/ConfigOptions")
local configSet = {}
local function applyConfig(config)
	for var in pairs(configSet) do build.configTab.input[var] = nil end
	for var in pairs(HAZARD_COUNTS) do build.configTab.input[var] = nil end
	configSet = {}
	for var, value in pairs(config or {}) do
		build.configTab.input[var] = value
		configSet[var] = true
	end
	build.configTab:BuildModList()
end

-- Attribute nodes ("+5 to any Attribute"): each allocated one gives Strength, Dexterity or Intelligence. Path of
-- Building gives Strength to the ones it allocates on a path; here the nodes first meet the attribute requirements of
-- the gear and gems, and the rest go to the attribute that gives the best score.
local ATTRIBUTES = { "Str", "Dex", "Int" }   -- option 1, 2 and 3 of an attribute node
local freeAttribute = 1
local setAttributes, balanceAttributes

local function setup(req)
	local spec = build.spec
	local classId, ascId = findClass(spec, req.class, req.ascendancy)
	if spec.curClassId ~= classId then spec:SelectClass(classId) end
	spec:ResetNodes()
	for id in pairs(spec.hashOverrides) do   -- ResetNodes keeps the attribute choices of the previous build
		local original = spec.tree.nodes[id]
		if original and original.isAttribute then
			spec.hashOverrides[id] = nil
			if spec.nodes[id] then spec:ReplaceNode(spec.nodes[id], original) end
		end
	end
	spec:SelectAscendClass(ascId)
	build.characterLevel = req.level or 90
	build.characterLevelAutoMode = false
	for _, id in ipairs(req.nodes or {}) do
		local node = spec.nodes[tonumber(id)]
		if not node then fail("unknown passive node " .. tostring(id)) end
		node.alloc = true
		spec.allocNodes[node.id] = node
	end
	spec:BuildAllDependsAndPaths()
	equipGear(req.gear or "none")
	skillChoice = { combo = type(req.combo) == "table" and #req.combo > 0 and req.combo or nil,
		active = tonumber(req.active_skill), part = tonumber(req.skill_part), stages = tonumber(req.stages),
		extra = req.extra_skills }
	applyConfig(req.config)
	setSkill(req.skill, req.supports)
	build.buildFlag = true
	pob.frame()
	if type(req.attributes) == "table" then   -- the choices of a computed build: {str=[ids], dex=[ids], int=[ids]}
		local choice = {}
		for index, key in ipairs({ "str", "dex", "int" }) do
			for _, id in ipairs(req.attributes[key] or {}) do
				local node = spec.allocNodes[tonumber(id)]
				if node and node.isAttribute then choice[node.id] = index end
			end
		end
		setAttributes(choice)
	else
		balanceAttributes(req.objective or {}, true)
	end
	build.buildFlag = true   -- the warnings follow the final attributes
	pob.frame()
end

-- The damage of a build: its own, or its minions' when that is higher (minion skills).
-- Skills triggered by the distance travelled (Volcanic Steps of Ancestral Cry: every 12 units, 1.2 m). Path of
-- Building computes them at attack speed; the Atlas uses the steps per second instead: base movement speed (3.7 m/s,
-- an assumption) times the build's movement speed modifier, moving half of the time (mixed combat, user's choice),
-- divided by the distance per trigger. Requests may change both with config atlasMoveSpeed and atlasMoveShare.
local TRAVEL_TRIGGERS = { ["Volcanic Steps"] = { skill = "AncestralCryPlayer", stat = "ancestral_cry_triggers_shockwave_every_X_units_travelled" } }
local MOVE_SPEED, MOVE_SHARE = 3.7, 0.5
local travel   -- nil: not looked up yet; false: not a travel trigger; else { units = distance per trigger }
local function findTravel()
	if travel ~= nil then return travel end
	travel = false
	local env = build.calcsTab.mainEnv
	local main = env and env.player.mainSkill
	local name = main and main.activeEffect and main.activeEffect.grantedEffect.name
	local rule = name and TRAVEL_TRIGGERS[name]
	local source = rule and data.skills[rule.skill]
	for _, set in ipairs(source and source.statSets or {}) do
		for _, stat in ipairs(set.constantStats or {}) do
			if stat[1] == rule.stat then travel = { units = stat[2] } end
		end
	end
	return travel
end
function setTravelFactor(out)
	if not findTravel() then return out end
	local speed = tonumber(build.configTab.input.atlasMoveSpeed) or MOVE_SPEED
	local share = tonumber(build.configTab.input.atlasMoveShare) or MOVE_SHARE
	local rate = speed * (out.EffectiveMovementSpeedMod or 1) * share / (travel.units / 10)
	out.AtlasTriggersPerSecond = rate
	out.AtlasTravelFactor = (out.Speed or 0) > 0 and rate / out.Speed or 1
	return out
end

-- The damage by type, as shares of the total (0..1): hits split by the average hit of each type, damage over time by
-- the type of each ailment or dot (ignite and burning ground fire; bleed and corrupting blood physical; poison,
-- caustic ground and decay chaos; the skill's own dot by its type). From the output that damage() counts.
local DAMAGE_TYPES = { "Physical", "Fire", "Cold", "Lightning", "Chaos" }
local function damageShares(out)
	if type(out.Minion) == "table" and (out.Minion.CombinedDPS or 0) > (out.CombinedDPS or 0) then out = out.Minion end
	local amounts = {}
	for _, kind in ipairs(DAMAGE_TYPES) do amounts[kind] = 0 end
	local dots = {
		Fire = (out.TotalIgniteDPS or out.IgniteDPS or 0) + (out.BurningGroundDPS or 0),
		Physical = (out.TotalBleedDPS or out.BleedDPS or 0) + (out.CorruptingBloodDPS or 0),
		Chaos = (out.TotalPoisonDPS or out.PoisonDPS or 0) + (out.CausticGroundDPS or 0) + (out.DecayDPS or 0),
	}
	local ownDot, ownDotTypes = out.TotalDot or 0, 0
	for _, kind in ipairs(DAMAGE_TYPES) do ownDotTypes = ownDotTypes + (out[kind .. "Dot"] or 0) end
	local dotTotal = ownDot
	for kind, value in pairs(dots) do amounts[kind] = amounts[kind] + value dotTotal = dotTotal + value end
	for _, kind in ipairs(DAMAGE_TYPES) do
		if ownDotTypes > 0 then amounts[kind] = amounts[kind] + ownDot * (out[kind .. "Dot"] or 0) / ownDotTypes end
	end
	local hits = math.max((out.CombinedDPS or out.TotalDPS or 0) - math.min(dotTotal, out.TotalDotDPS or dotTotal), 0)
	-- attacks keep the average hit of each type in the output of each hand
	local hitAverage, hitTotal = {}, 0
	for _, kind in ipairs(DAMAGE_TYPES) do
		local key = kind .. "HitAverage"
		local value = out[key] or 0
		if value == 0 then
			value = (type(out.MainHand) == "table" and out.MainHand[key] or 0) + (type(out.OffHand) == "table" and out.OffHand[key] or 0)
		end
		hitAverage[kind], hitTotal = value, hitTotal + value
	end
	if hitTotal > 0 then
		for _, kind in ipairs(DAMAGE_TYPES) do amounts[kind] = amounts[kind] + hits * hitAverage[kind] / hitTotal end
	end
	local total = 0
	for _, kind in ipairs(DAMAGE_TYPES) do total = total + amounts[kind] end
	local shares = {}
	for _, kind in ipairs(DAMAGE_TYPES) do shares[kind] = total > 0 and amounts[kind] / total or 0 end
	return shares
end

local function damage(out)
	if out.AtlasComboDPS then return out.AtlasComboDPS end
	local dps = (out.CombinedDPS or out.TotalDPS or 0) * (out.AtlasTrapFactor or 1) * (out.AtlasTravelFactor or 1)
	if type(out.Minion) == "table" then dps = math.max(dps, out.Minion.CombinedDPS or out.Minion.TotalDPS or 0) end
	return dps
end

local STATS = { "CombinedDPS", "TotalDPS", "TotalDot", "Life", "EnergyShield", "Mana", "Spirit", "TotalEHP",
	"Armour", "Evasion", "FireResist", "ColdResist", "LightningResist", "ChaosResist", "Speed", "CritChance",
	"Str", "Dex", "Int", "ReqStr", "ReqDex", "ReqInt" }

local function summary()
	local spec, out = build.spec, build.calcsTab.mainOutput
	if findTrap() and not out.AtlasTrapFactor and not out.AtlasComboDPS then   -- a frame rebuilds the output
		if trap.combo then setCombo(out) else setTrapFactor(out, throwOutput()) end
	end
	if not out.AtlasTravelFactor then setTravelFactor(out) end
	local stats = {}
	for _, k in ipairs(STATS) do if type(out[k]) == "number" then stats[k] = out[k] end end
	stats.Damage = damage(out)
	if out.AtlasComboDPS then   -- a combo of traps: the damage of each, added up in Damage
		stats.TrapsPerSecond = out.AtlasTrapsPerSecond
	elseif out.AtlasTrapFactor then   -- a trap: the damage of one trap, the traps per second and the rearm chance used
		stats.TrapsPerSecond, stats.RearmChance, stats.TrapFactor = out.AtlasTrapsPerSecond, out.AtlasRearmChance, out.AtlasTrapFactor
	end
	-- the share of each damage type, in percent: SharePhysical, ShareFire, ShareCold, ShareLightning, ShareChaos
	for kind, share in pairs(out.AtlasDamageShares or damageShares(out)) do stats["Share" .. kind] = share * 100 end
	if out.AtlasTravelFactor then   -- a skill triggered by distance travelled: its triggers per second
		stats.TriggersPerSecond, stats.TravelFactor = out.AtlasTriggersPerSecond, out.AtlasTravelFactor
	end
	local used, asc = spec:CountAllocNodes()
	local budget, ascBudget = pointBudget(build.characterLevel)
	local nodes, notables = {}, {}
	local attributes = { str = {}, dex = {}, int = {} }
	local attributeKey = { Strength = "str", Dexterity = "dex", Intelligence = "int" }
	for id, node in pairs(spec.allocNodes) do
		if node.isAttribute and attributeKey[node.dn] then table.insert(attributes[attributeKey[node.dn]], id) end
		if node.type ~= "ClassStart" and node.type ~= "AscendClassStart" then nodes[#nodes + 1] = id end
		if node.isNotable or node.isKeystone then notables[#notables + 1] = node.dn end
	end
	table.sort(nodes) table.sort(notables)
	for _, list in pairs(attributes) do table.sort(list) end
	local warnings = {}
	for _, line in ipairs(build.controls.warnings and build.controls.warnings.lines or {}) do warnings[#warnings + 1] = line end
	local gems = {}
	for _, gem in ipairs(build.skillsTab.socketGroupList[1] and build.skillsTab.socketGroupList[1].gemList or {}) do
		gems[#gems + 1] = gem.nameSpec
	end
	local mainSkill = build.calcsTab.mainEnv and build.calcsTab.mainEnv.player.mainSkill
	return { stats = stats, minion = mainSkill ~= nil and mainSkill.minion ~= nil,
		points = { used = used, budget = budget, ascendancy = asc, ascendancyBudget = ascBudget },
		nodes = nodes, notables = notables, attributes = attributes, gems = gems, warnings = warnings,
		combo = out.AtlasComboParts, xml = build:SaveDB("atlas") }
end

-- Optimisation -------------------------------------------------------------------------------------------------------
-- Score: DPS^a * EHP^b, times a penalty for every attribute requirement that is not met.
-- The share (0..1) of a damage type, or of Elemental (Fire + Cold + Lightning), in an output.
local TYPE_GROUPS = { Elemental = { "Fire", "Cold", "Lightning" } }
local function typeShare(out, kind)
	local shares = out.AtlasDamageShares or damageShares(out)
	local total = 0
	for _, k in ipairs(TYPE_GROUPS[kind] or { kind }) do total = total + (shares[k] or 0) end
	return total
end

-- Objective: DPS^dps * EHP^ehp. With damage_type (Physical, Fire, Cold, Lightning, Chaos or Elemental) the DPS is only
-- that type's (total DPS times its share), so the optimiser chooses conversions and supports of that type even when a
-- build of another type would deal more in total.
local function score(out, objective)
	local dps = damage(out)
	if objective.damage_type then dps = dps * typeShare(out, objective.damage_type) end
	local ehp = out.TotalEHP or ((out.Life or 0) + (out.EnergyShield or 0))
	local value = math.max(dps, 0) ^ (objective.dps or 1) * math.max(ehp, 1) ^ (objective.ehp or 0.5)
	for _, a in ipairs({ "Str", "Dex", "Int" }) do
		local req, have = out["Req" .. a] or 0, out[a] or 0
		if req > 0 and have < req then value = value * (have / req) ^ 4 end
	end
	return value
end

-- Traps: Path of Building computes the damage of the triggered skill at attack speed and ignores the trap's cooldown.
-- The damage per second is that damage times (traps thrown per second / attack speed) times (1 + rearm chance), with
-- the throws per second and the rearm chance taken from the throw skill (cooldown, cooldown recovery, rearm).
-- trap.sources: the traps whose damage is counted, each { main = index of its damage skill, thrower = index of its
-- throw } in the socket group's skill list. One source for a trap skill; several for a combo ("combo": the traps a meta
-- trap such as Weaver's Trap throws together, each with its own cooldown and rearm, with the supports of the group).
function findTrap()
	if trap ~= nil then return trap end
	trap = false
	local group = build.skillsTab.socketGroupList[1]
	local env = build.calcsTab.mainEnv
	local list = group and group.displaySkillList or {}
	local function find(name, skillType)
		for index, skill in ipairs(list) do
			local effect = skill.activeEffect and skill.activeEffect.grantedEffect
			if effect and effect.name == name and skill.skillTypes and skill.skillTypes[skillType] then return index end
		end
	end
	if skillChoice.combo then
		local sources = {}
		for _, name in ipairs(skillChoice.combo) do
			local main, thrower = find(name, SkillType.TriggeredByTrap), find(name, SkillType.ThrowsTrap)
			if main and thrower then sources[#sources + 1] = { name = name, main = main, thrower = thrower } end
		end
		if #sources > 0 then
			trap = { sources = sources, combo = true }
			if group.mainActiveSkill ~= sources[1].main then   -- the main output (defences, warnings) of the first trap
				group.mainActiveSkill = sources[1].main
				build.calcsTab:BuildOutput()
			end
		end
		return trap
	end
	local main = env and env.player.mainSkill
	if group and main and main.skillTypes and main.skillTypes[SkillType.TriggeredByTrap] then
		for index, skill in ipairs(list) do
			if skill.skillTypes and skill.skillTypes[SkillType.ThrowsTrap] then
				trap = { sources = { { main = group.mainActiveSkill, thrower = index } } }
				break
			end
		end
	end
	return trap
end

-- The output of skill number `index` of the group, with Path of Building's calculator (override: nodes to add)
local function skillOutput(index, override)
	local group = build.skillsTab.socketGroupList[1]
	local keep = group.mainActiveSkill
	group.mainActiveSkill = index
	local env = build.calcsTab.calcs.initEnv(build, "CALCULATOR", override or {})
	build.calcsTab.calcs.perform(env, true)
	group.mainActiveSkill = keep
	return env.player.output, env.player.mainSkill
end

function throwOutput(override, thrower)
	local out, skill = skillOutput(thrower or trap.sources[1].thrower, override)
	-- Path of Building caps the rearm chance at 100%; a Surpassing chance goes past it (130%: one rearm, and a second
	-- one 30% of the time), so the uncapped sum is kept as well
	out.AtlasRearmUncapped = skill and skill.skillModList and skill.skillCfg
		and skill.skillModList:Sum("BASE", skill.skillCfg, "HazardRearmChance") or out.HazardRearmChance
	return out
end

function setTrapFactor(out, throw)
	local speed, rate = out.Speed or 0, throw.Speed or 0
	out.AtlasTrapsPerSecond = rate
	out.AtlasRearmChance = math.max(throw.AtlasRearmUncapped or 0, throw.HazardRearmChance or 0)
	out.AtlasTrapFactor = (speed > 0 and rate > 0) and math.min(rate, speed) / speed * (1 + out.AtlasRearmChance / 100) or 1
	return out
end

-- A combo: the damage of every trap, each from its own damage skill and throw, added up in out.AtlasComboDPS.
function setCombo(out, override)
	local total, rate, hazards, parts = 0, 0, 0, {}
	for _, source in ipairs(trap.sources) do
		local part = setTrapFactor(skillOutput(source.main, override), throwOutput(override, source.thrower))
		local dps = (part.CombinedDPS or part.TotalDPS or 0) * part.AtlasTrapFactor
		total, rate = total + dps, rate + part.AtlasTrapsPerSecond
		hazards = hazards + part.AtlasTrapsPerSecond * (1 + part.AtlasRearmChance / 100)
		parts[#parts + 1] = { skill = source.name, dps = dps, trapsPerSecond = part.AtlasTrapsPerSecond,
			rearmChance = part.AtlasRearmChance, shares = damageShares(part) }
	end
	local shares = {}
	for _, kind in ipairs(DAMAGE_TYPES) do
		shares[kind] = 0
		for _, part in ipairs(parts) do shares[kind] = shares[kind] + (total > 0 and part.shares[kind] * part.dps / total or 0) end
	end
	out.AtlasDamageShares = shares
	out.AtlasComboDPS, out.AtlasComboParts = total, parts
	out.AtlasTrapsPerSecond, out.AtlasHazardsPerSecond = rate, hazards
	return out
end

-- The damage of a candidate in the optimiser (calcFunc of Path of Building's calculator), with the trap correction.
local function calcWith(calcFunc, override)
	local out = calcFunc(override)
	if trap and trap.combo then
		setCombo(out, override)
	elseif trap then
		setTrapFactor(out, throwOutput(override))
		out.AtlasHazardsPerSecond = out.AtlasTrapsPerSecond * (1 + out.AtlasRearmChance / 100)
	end
	return setTravelFactor(out)
end

-- The trap correction of the main output; hazards triggered recently and in the past 8 seconds (for "per Hazard
-- triggered" notables) from the traps per second, unless the request sets them in its config.
local function applyTrap()
	local out = build.calcsTab.mainOutput
	if trap.combo then
		setCombo(out)
	else
		setTrapFactor(out, throwOutput())
		out.AtlasHazardsPerSecond = out.AtlasTrapsPerSecond * (1 + out.AtlasRearmChance / 100)
	end
	return out
end

local function recalc()
	build.calcsTab:BuildOutput()
	setTravelFactor(build.calcsTab.mainOutput)
	if findTrap() then
		local out = applyTrap()
		local changed = false
		for var, seconds in pairs(HAZARD_COUNTS) do
			if not configSet[var] then
				local count = math.floor(out.AtlasHazardsPerSecond * seconds)
				if build.configTab.input[var] ~= count then build.configTab.input[var] = count changed = true end
			end
		end
		if changed then
			build.configTab:BuildModList()
			build.calcsTab:BuildOutput()
			applyTrap()
		end
	end
end

function setAttributes(choice)
	local spec = build.spec
	for id, index in pairs(choice) do spec:SwitchAttributeNode(id, index) end
	spec:BuildAllDependsAndPaths()
	recalc()
end

local refineAttributes
function balanceAttributes(objective, tryEvery)
	local ids = {}
	for id, node in pairs(build.spec.allocNodes) do if node.isAttribute then ids[#ids + 1] = id end end
	if #ids == 0 then return end
	table.sort(ids)
	local function plan(free)
		local choice = {}
		for _, id in ipairs(ids) do choice[id] = free end
		setAttributes(choice)
		local out = build.calcsTab.mainOutput
		local spare = math.floor(((out[ATTRIBUTES[free]] or 0) - (out["Req" .. ATTRIBUTES[free]] or 0)) / 5)
		local k = 1
		for a = 1, 3 do
			if a ~= free then
				local need = math.ceil(math.max(0, (out["Req" .. ATTRIBUTES[a]] or 0) - (out[ATTRIBUTES[a]] or 0)) / 5)
				while need > 0 and spare > 0 and k <= #ids do
					choice[ids[k]] = a
					k, need, spare = k + 1, need - 1, spare - 1
				end
			end
		end
		setAttributes(choice)
		return choice, score(build.calcsTab.mainOutput, objective)
	end
	if not tryEvery then
		plan(freeAttribute)
		return
	end
	local best, bestScore, bestFree
	for free = 1, 3 do
		local choice, value = plan(free)
		if not bestScore or value > bestScore then best, bestScore, bestFree = choice, value, free end
	end
	freeAttribute = bestFree
	build.spec.attributeIndex = bestFree
	setAttributes(best)
	if tryEvery == "refine" then refineAttributes(objective, ids, best, bestScore) end
end

-- A mixed split: the plan above puts every free node on one attribute, but an attribute can stop paying before the
-- last node (Dexterity of an attack: accuracy up to 100% chance to hit, then nothing; Strength: life). Moves groups of
-- nodes (half of them, then fewer, down to one) from one attribute to another while the score grows.
refineAttributes = function(objective, ids, choice, current)
	local improved = true
	while improved do
		improved = false
		for from = 1, 3 do
			for to = 1, 3 do
				if from ~= to then
					local count = 0
					for _, id in ipairs(ids) do if choice[id] == from then count = count + 1 end end
					local step = math.ceil(count / 2)
					while step >= 1 do
						local moved, trial = 0, {}
						for _, id in ipairs(ids) do
							trial[id] = choice[id]
							if choice[id] == from and moved < step then trial[id] = to moved = moved + 1 end
						end
						if moved == 0 then break end
						setAttributes(trial)
						local value = score(build.calcsTab.mainOutput, objective)
						if value > current * 1.0001 then
							choice, current, improved = trial, value, true
						else
							step = step == 1 and 0 or math.ceil(step / 2)
						end
					end
				end
			end
		end
	end
	setAttributes(choice)
end

local function optimizeTree(objective, budget, ascBudget, maxCost)
	local spec = build.spec
	local steps = 0
	local function pass(onlyAscendancy, allowZero)
		while true do
			local calcFunc, base = build.calcsTab:GetMiscCalculator()
			if findTrap() then base = calcWith(calcFunc, {}) end
			local current = score(base, objective)
			local used, ascUsed = spec:CountAllocNodes()
			local best, bestRatio
			for _, node in pairs(spec.nodes) do
				if not node.alloc and node.path and not node.isMultipleChoiceOption then
					local isAsc = node.ascendancyName ~= nil
					local cost = #node.path
					local eligible
					if isAsc then
						eligible = node.ascendancyName == spec.curAscendClassName and cost <= ascBudget - ascUsed
					else
						eligible = not onlyAscendancy and cost <= math.min(budget - used, maxCost)
							and (node.isNotable or node.isKeystone or (node.type == "Normal" and cost <= 2))
					end
					if eligible then
						local add = {}
						for _, p in ipairs(node.path) do add[p] = true end
						local ratio = (score(calcWith(calcFunc, { addNodes = add }), objective) - current) / cost
						if (ratio > 0 or (allowZero and ratio >= 0)) and (not bestRatio or ratio > bestRatio) then
							best, bestRatio = node, ratio
						end
					end
				end
			end
			if not best then return end
			spec.attributeIndex = freeAttribute
			spec:AllocNode(best)
			spec:BuildAllDependsAndPaths()
			recalc()
			steps = steps + 1
			balanceAttributes(objective, steps % 10 == 0)
		end
	end
	pass(false, false)
	balanceAttributes(objective, "refine")
	pass(true, true)   -- the remaining ascendancy points go to the best ascendancy nodes, even without a measured gain
	return steps
end

local function supportCandidates()
	local activeSkill = build.calcsTab.mainEnv and build.calcsTab.mainEnv.player.mainSkill
	local list = {}
	if not activeSkill then return list end
	for _, gem in ipairs(supportGems) do
		if calcLib.canGrantedEffectSupportActiveSkill(gem.grantedEffect, activeSkill) then list[#list + 1] = gem end
	end
	return list
end

-- Greedy choice of supports: at most one per gem family, as in the game.
local function optimizeSupports(skill, objective, slots)
	local candidates = supportCandidates()
	local chosen, families = {}, {}
	setSkill(skill, chosen) recalc()
	local current = score(build.calcsTab.mainOutput, objective)
	for round = 1, slots do
		local best, bestValue, values = nil, nil, {}
		for _, gem in ipairs(candidates) do
			local family = gem.gemFamily or gem.name
			if not families[family] then
				local trial = { unpack(chosen) }
				trial[#trial + 1] = gem.name
				setSkill(skill, trial) recalc()
				local value = score(build.calcsTab.mainOutput, objective)
				values[gem] = value
				if value > current and (not bestValue or value > bestValue) then best, bestValue = gem, value end
			end
		end
		if not best then break end
		if round == 1 then   -- later rounds try only the 25 best of the first one
			table.sort(candidates, function(a, b) return (values[a] or 0) > (values[b] or 0) end)
			for i = #candidates, 26, -1 do candidates[i] = nil end
		end
		chosen[#chosen + 1] = best.name
		families[best.gemFamily or best.name] = true
		current = bestValue
	end
	setSkill(skill, chosen) recalc()
	return chosen, #candidates
end

-- Requests -----------------------------------------------------------------------------------------------------------
local handlers = {}

function handlers.classes()
	local classes = {}
	for _, class in pairs(build.spec.tree.classes) do
		local asc = {}
		for _, a in pairs(class.classes) do if a.name ~= "None" then asc[#asc + 1] = a.name end end
		table.sort(asc)
		classes[#classes + 1] = { name = class.name, ascendancies = asc }
	end
	table.sort(classes, function(a, b) return a.name < b.name end)
	return { classes = classes, gear = (function() local g = {} for k in pairs(GEAR) do g[#g + 1] = k end table.sort(g) return g end)() }
end

function handlers.skills()
	local list = {}
	for _, gem in ipairs(activeGems) do
		list[#list + 1] = { name = gem.name, tags = gem.tagString, weapon = gem.weaponRequirements,
			str = gem.reqStr, dex = gem.reqDex, int = gem.reqInt }
	end
	return { skills = list, supports = #supportGems }
end

-- With a damage type (objective.damage_type, or damage_type in an eval): stats.TypeDamage = the DPS of that type.
local function addTypeDamage(result, kind)
	if not kind or not result.stats then return result end
	local share = 0
	for _, k in ipairs(TYPE_GROUPS[kind] or { kind }) do share = share + (result.stats["Share" .. k] or 0) end
	result.stats.TypeDamage = (result.stats.Damage or 0) * share / 100
	result.damageType = kind
	return result
end

function handlers.eval(req)
	setup(req)
	return addTypeDamage(summary(), req.damage_type)
end

function handlers.optimize(req)
	local t = os.clock()
	local objective = req.objective or {}
	setup(req)
	local budget, ascBudget = pointBudget(build.characterLevel)
	local slots = req.support_slots or 5
	local supports, compatible = optimizeSupports(req.skill, objective, slots)
	local steps = optimizeTree(objective, budget, ascBudget, req.max_path or 12)
	supports = optimizeSupports(req.skill, objective, slots)   -- the tree may change the best supports
	balanceAttributes(objective, "refine")                      -- and the supports the attribute requirements
	build.buildFlag = true
	pob.frame()
	local result = summary()
	result.supports = supports
	result.compatibleSupports = compatible
	result.treeSteps = steps
	result.seconds = os.clock() - t
	return addTypeDamage(result, objective.damage_type)
end

-- What the skill gem can calculate: its active skills and their parts, with the damage of each choice.
function handlers.skill_info(req)
	setup(req)
	local group = build.skillsTab.socketGroupList[1]
	local list = group and group.displaySkillList or {}
	local skills = {}
	for i, activeSkill in ipairs(list) do
		local effect = activeSkill.activeEffect.grantedEffect
		local entry = { active_skill = i, name = effect.name, minion = activeSkill.minion ~= nil, parts = {} }
		local parts = effect.parts or { { name = "(whole skill)" } }
		for j, part in ipairs(parts) do
			skillChoice = { active = i, part = effect.parts and j or nil, stages = tonumber(req.stages), extra = req.extra_skills }
			setSkill(req.skill, req.supports)
			build.calcsTab:BuildOutput()
			entry.parts[#entry.parts + 1] = { skill_part = effect.parts and j or nil, name = part.name,
				damage = damage(build.calcsTab.mainOutput) }
		end
		skills[#skills + 1] = entry
	end
	skillChoice = {}
	-- the configuration options Path of Building shows for these skills
	local names = {}
	for _, activeSkill in ipairs(list) do
		local effect = activeSkill.activeEffect.grantedEffect
		names[effect.name] = true
		if effect.id then names[effect.id] = true end
	end
	local options = {}
	for _, option in ipairs(configOptions) do
		local ifSkill = option.ifSkill
		local match = false
		if type(ifSkill) == "string" then match = names[ifSkill]
		elseif type(ifSkill) == "table" then for _, s in ipairs(ifSkill) do if names[s] then match = true end end end
		if match and option.var then
			options[#options + 1] = { var = option.var, label = StripEscapes(option.label or ""), type = option.type,
				default = option.defaultState, tooltip = option.tooltip and StripEscapes(option.tooltip) or nil }
		end
	end
	return { skill = req.skill, active_skills = skills, config_options = options }
end

function handlers.search_tree(req)
	local spec = build.spec
	local classId, ascId = findClass(spec, req.class, req.ascendancy)
	if spec.curClassId ~= classId then spec:SelectClass(classId) end
	spec:ResetNodes()
	spec:SelectAscendClass(ascId)
	spec:BuildAllDependsAndPaths()
	local query = (req.query or ""):lower()
	local hits = {}
	for id, node in pairs(spec.nodes) do
		if (node.isNotable or node.isKeystone or (node.ascendancyName and node.ascendancyName == spec.curAscendClassName))
			and node.path then
			local text = table.concat(node.sd or {}, " | ")
			if query == "" or text:lower():find(query, 1, true) or node.dn:lower():find(query, 1, true) then
				hits[#hits + 1] = { id = id, name = node.dn, kind = node.isKeystone and "keystone" or node.ascendancyName and "ascendancy" or "notable",
					cost = #node.path, stats = node.sd }
			end
		end
	end
	table.sort(hits, function(a, b) return a.cost < b.cost or (a.cost == b.cost and a.name < b.name) end)
	local limit = req.limit or 30
	local total = #hits
	for i = #hits, limit + 1, -1 do hits[i] = nil end
	return { matches = total, nodes = hits }
end

-- collect more often than LuaJIT's default (a new cycle when memory doubles): each optimisation builds thousands of
-- calculations, and the default let one engine reach about 1.7 GB
collectgarbage("setpause", 110)
for line in io.lines() do
	local req = json.decode(line)
	local ok, result = pcall(function()
		if type(req) ~= "table" or not handlers[req.op] then fail("unknown request") end
		return handlers[req.op](req)
	end)
	if ok then result.ok = true
	else result = { ok = false, error = type(result) == "table" and result.message or tostring(result) } end
	io.write(json.encode(result), "\n")
	io.flush()
	-- free the builds of this request before the next one: an optimisation leaves about a gigabyte of garbage
	collectgarbage("collect")
end
