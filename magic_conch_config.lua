---@class MagicConchConfig
---@field Init fun(mod: table): table
---@field Load fun(mod: table): boolean
---@field Save fun(mod: table)
---@field Reset fun(mod: table)
local MagicConch_Config = {}
local MagicConch_Hud = include("magic_conch_hud")

local VERSION = "1.0" -- Version of the mod
MagicConch_Config.VERSION = VERSION

-- Default Config
local DefaultConfig = {
    enabled = true,
    deleteMode = false, -- Delete Mode  
    language = "Auto",   -- "Auto", "EN", "KR" (edit in magic_conch_lang.lua)
    forcedReply = "None", -- Forced Reply mode: "None", "Positive", "Neutral", "Negative"
    hotkey = Keyboard.KEY_N,
    displayStyle = 1, -- 0: Fortune Machine Style, 1: Item-like Style
    debugMode = false, -- Debug Mode
    debugHudX = 60,    -- Debug HUD X coordinate (default 60)
    debugHudY = 40,    -- Debug HUD Y coordinate (default 40)
    attemptsPerRoom = 0, -- Number of attempts allowed per room (0 = unlimited)
    attemptsPerFloor = 0, -- Number of attempts allowed per floor (0 = unlimited)
    
    -- UI Positions
    counterRight = MagicConch_Hud.DEFAULT_RIGHT,   -- usage text, points from the right edge (plus HUD Offset)
    counterBottom = MagicConch_Hud.DEFAULT_BOTTOM, -- usage text, points from the bottom edge (plus HUD Offset)
    resultPosition = false, -- false: native HUD; {x,y}: custom result text top-left
    
    -- Probability Weights (Total doesn't need to be 100, but Recommended)
    chances = {
        positive = 40,
        neutral = 20,
        negative = 40
    },

    -- Timing Settings (in frames, 30fps)
    timing = {
        shake = 15,        -- Screen Shake (0.5s)
        wait = 45,         -- Wait Time (1.5s)
        display = 60,     -- Display Time (2s)
        cooldown = 0      -- Cooldown (0s)
    }
}

-- JSON library for saving and loading config
local json = nil
pcall(function() json = require("json") end)
if not json then
    json = {
        encode = function(data) return tostring(data) end,
        decode = function(str) return {} end,
    }
end

-- Initialize the config table
---@param mod table
---@return table
function MagicConch_Config.Init(mod)
    mod.Config = {}
    for k, v in pairs(DefaultConfig) do
        if mod.Config[k] == nil then
            mod.Config[k] = v
        end
    end
    mod.Config.Version = VERSION
    return mod.Config
end

-- Dev tools append "__MCQ__CMD|<console command>" lines after the JSON blob
-- (tools/queue.sh). They are kept until TakeQueue hands them to the game.
local QUEUE_PREFIX = "__MCQ__"

-- Internal: split the save file into the JSON text and queued lines
local function readRaw(mod)
    if not mod:HasData() then return "", {} end
    local ok, raw = pcall(function() return Isaac.LoadModData(mod) end)
    if not ok or type(raw) ~= "string" then return "", {} end
    local body, queue = {}, {}
    for line in raw:gmatch("[^\r\n]+") do
        if line:sub(1, #QUEUE_PREFIX) == QUEUE_PREFIX then
            queue[#queue + 1] = line
        else
            body[#body + 1] = line
        end
    end
    return table.concat(body, "\n"), queue
end

-- Internal: load full saved blob
local function loadAll(mod)
    local body, queue = readRaw(mod)
    local ok, data = pcall(function() return json.decode(body) end)
    if ok and type(data) == "table" then
        return data, queue
    end
    return {}, queue
end

-- Internal: write the blob, keeping queued lines that were not consumed yet
local function writeAll(mod, data, queue)
    local lines = { json.encode(data) }
    for _, line in ipairs(queue) do lines[#lines + 1] = line end
    Isaac.SaveModData(mod, table.concat(lines, "\n"))
end

-- Remove queued lines from the save file and return them as { kind, text }
function MagicConch_Config.TakeQueue(mod)
    local body, queue = readRaw(mod)
    if #queue == 0 then return {} end
    Isaac.SaveModData(mod, body ~= "" and body or "{}")
    local entries = {}
    for _, line in ipairs(queue) do
        local kind, text = line:sub(#QUEUE_PREFIX + 1):match("^(%u+)|(.+)$")
        if kind then entries[#entries + 1] = { kind = kind, text = text } end
    end
    return entries
end

-- Load the config
---@param mod table
---@return boolean
function MagicConch_Config.Load(mod)
    local data = loadAll(mod)
    -- Support both new (nested) and legacy (flat) formats
    local source = data.config or data
    if type(source) == "table" then
        for k, v in pairs(DefaultConfig) do
            if source[k] ~= nil then
                mod.Config[k] = source[k]
            end
        end
        if source.counterRight == nil then
            MagicConch_Hud.MigrateLegacy(mod.Config, source.iconX, source.iconY)
        end
        return true
    end
    return false
end

-- Save the config
function MagicConch_Config.Save(mod)
    -- Preserve existing runtime/state while updating config
    local data, queue = loadAll(mod)
    data.config = mod.Config
    data.version = VERSION
    writeAll(mod, data, queue)
end

-- Runtime (per-run) persistence helpers
function MagicConch_Config.SaveRuntime(mod, runtime)
    local data, queue = loadAll(mod)
    data.config = data.config or mod.Config or {}
    data.runtime = runtime or {}
    data.version = VERSION
    writeAll(mod, data, queue)
end

function MagicConch_Config.LoadRuntime(mod)
    local data = loadAll(mod)
    if type(data.runtime) == "table" then
        return data.runtime
    end
    return nil
end

-- Reset the config
function MagicConch_Config.Reset(mod)
    for k, v in pairs(DefaultConfig) do
        mod.Config[k] = v
    end
    MagicConch_Config.Save(mod)
end

---@type MagicConchConfig
return MagicConch_Config
