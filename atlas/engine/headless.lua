-- Headless layer for Path of Building (PoE2): stand-ins for the SimpleGraphic host, written for this project.
-- Run with the working directory set to the Path of Building folder. No network: sub-scripts never start.
package.path = "./lua/?.lua;./lua/?/init.lua;" .. package.path
package.cpath = "./?.dll;" .. package.cpath
local USER_PATH = os.getenv("POB_USER_PATH") or "."
local t0 = os.clock()
local mainObject
local noop = function() end

-- Image handles
local imageHandleClass = {}
imageHandleClass.__index = imageHandleClass
function NewImageHandle() return setmetatable({}, imageHandleClass) end
function imageHandleClass:Load(fileName) self.valid = true end
function imageHandleClass:Unload() self.valid = false end
function imageHandleClass:IsValid() return self.valid end
function imageHandleClass:IsLoading() return false end
function imageHandleClass:SetLoadingPriority() end
function imageHandleClass:ImageSize() return 1, 1 end

-- Rendering
RenderInit = noop
function GetScreenSize() return 1920, 1080 end
function GetScreenScale() return 1.0 end
function GetDPIScaleOverridePercent() return 0 end
SetDPIScaleOverridePercent = noop
SetClearColor = noop; SetDrawLayer = noop; SetViewport = noop; SetDrawColor = noop
DrawImage = noop; DrawImageQuad = noop; DrawString = noop
function DrawStringWidth(height, font, text) return #(text or "") * height / 2 end
function DrawStringCursorIndex() return 0 end
function StripEscapes(text) return (text:gsub("%^%d", ""):gsub("%^x%x%x%x%x%x%x", "")) end
function GetAsyncCount() return 0 end

-- Window and input
SetWindowTitle = noop
function GetCursorPos() return 0, 0 end
SetCursorPos = noop; ShowCursor = noop
function IsKeyDown() return false end
Copy = noop
function Paste() return nil end
function Deflate(data) return "" end
function Inflate(data) return "" end

-- System
function GetTime() return math.floor((os.clock() - t0) * 1000) end
function GetScriptPath() return "." end
function GetRuntimePath() return "." end
function GetUserPath() return USER_PATH end
function GetWorkDir() return "." end
SetWorkDir = noop
function MakeDir(path) os.execute('mkdir "' .. path:gsub("/", "\\") .. '" 2>nul') return true end
function RemoveDir() return true end
function LaunchSubScript() return nil end   -- update checks and downloads never run
AbortSubScript = noop
function IsSubScriptRunning() return false end
-- Path of Building's 64-bit flag operations (OR64, AND64, XOR64 in Data/Global.lua) combine the low 32 bits with
-- LuaJIT's bit library, which returns them signed: when bit 31 is set (ModFlag.Trap) the result turns negative and the
-- next operation sets every high flag, so a trap weapon counted as one-handed, two-handed, melee and ranged at once.
-- They are replaced right after Data/Global.lua, before the calculation modules keep them in locals.
local function fix64()
	local bor, band, bxor, floor = bit.bor, bit.band, bit.bxor, math.floor
	local HIGH, LOW = 0x1FFFFF, 0x100000000
	local function combine(op)
		return function(a, b)
			local high = op(floor(a / LOW), floor(b / LOW)) % LOW
			local low = op(a % LOW, b % LOW) % LOW
			return band(high, HIGH) * LOW + low
		end
	end
	local function chain(two)
		return function(a, b, ...)
			if b == nil then return a or 0 end
			local r = two(a, b)
			for i = 1, select("#", ...) do
				local v = select(i, ...)
				if v == nil then break end
				r = two(r, v)
			end
			return r
		end
	end
	OR64, AND64, XOR64 = chain(combine(bor)), chain(combine(band)), chain(combine(bxor))
end

function LoadModule(fileName, ...)
	if not fileName:match("%.lua$") then fileName = fileName .. ".lua" end
	local func, err = loadfile(fileName)
	if not func then error("LoadModule() error loading '" .. fileName .. "': " .. err) end
	if fileName == "Data/Global.lua" then
		local results = { func(...) }
		fix64()
		return unpack(results)
	end
	return func(...)
end
function PLoadModule(fileName, ...)
	if not fileName:match("%.lua$") then fileName = fileName .. ".lua" end
	local func, err = loadfile(fileName)
	if not func then return "PLoadModule() error loading '" .. fileName .. "': " .. err end
	local ret = { pcall(func, ...) }
	if ret[1] then table.remove(ret, 1); return nil, unpack(ret) end
	return ret[2]
end
function PCall(func, ...)
	local ret = { pcall(func, ...) }
	if ret[1] then table.remove(ret, 1); return nil, unpack(ret) end
	return ret[2]
end
function ConPrintf(fmt, ...) if os.getenv("POB_VERBOSE") then print(string.format(fmt, ...)) end end
ConPrintTable = noop; ConExecute = noop; ConClear = noop
SpawnProcess = noop; OpenURL = noop; SetProfiling = noop; Restart = noop; Exit = noop
TakeScreenshot = noop
function GetCloudProvider() return nil end
function SetMainObject(obj) mainObject = obj end

local l_require = require
function require(name)
	if name == "lcurl.safe" then return end   -- no network
	return l_require(name)
end

dofile("Launch.lua")
mainObject.continuousIntegrationMode = true
local function callback(name, ...)
	if mainObject[name] then return mainObject[name](mainObject, ...) end
end
callback("OnInit")
if mainObject.promptMsg then error("Path of Building start-up: " .. tostring(mainObject.promptMsg)) end
callback("OnFrame")

pob = { main = mainObject.main }
function pob.newBuild()
	mainObject.main:SetMode("BUILD", false, "Headless build")
	callback("OnFrame")
	return mainObject.main.modes["BUILD"]
end
function pob.loadXML(xmlText, name)
	mainObject.main:SetMode("BUILD", false, name or "Headless build", xmlText)
	callback("OnFrame")
	if mainObject.promptMsg then error("Path of Building: " .. tostring(mainObject.promptMsg)) end
	return mainObject.main.modes["BUILD"]
end
function pob.frame() callback("OnFrame") end
