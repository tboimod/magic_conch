local MagicConch_Render = {}
local MagicConch_Hud = include("magic_conch_hud")

-- Magic Conch icon sprite (initialized like hit counter mod)
local conchSprite = Sprite()
local spriteLoaded = false
local lastDeleteMode = nil

local function renderLine(text, x, y, r, g, b)
    Isaac.RenderText(text, x, y, r, g, b, 1)
end

-- Called only while the result is displaying. Coordinates are screen-space,
-- top-left of the first text line. This does not reposition the attempts icon.
function MagicConch_Render:RenderResult(result, fontObj)
    local position, font = result.position, fontObj and fontObj.font
    if not position or position.mode ~= "custom" or not font or not font:IsLoaded() then return end
    local x, y = position.x, position.y
    local function draw(text, atY)
        font:DrawStringUTF8(text, x + 1, atY + 1, KColor(0, 0, 0, 0.85), 0, false)
        font:DrawStringUTF8(text, x, atY, KColor(1, 1, 1, 1), 0, false)
    end
    draw(result.text, y)
    if result.displayStyle == 1 then draw("[" .. result.type .. "]", y + font:GetLineHeight() + 2) end
end

-- Initialize or update sprite based on config
local function updateSprite(mod)
    local currentDeleteMode = mod.Config.deleteMode
    
    -- Reload if not loaded OR if delete mode changed
    if not spriteLoaded or lastDeleteMode ~= currentDeleteMode then
        local success = pcall(function()
            conchSprite:Load("gfx/005.100_collectible.anm2", true)
            if currentDeleteMode then
                conchSprite:ReplaceSpritesheet(1, "gfx/MagicConchDel.png")
            else
                conchSprite:ReplaceSpritesheet(1, "gfx/MagicConch.png")
            end
            conchSprite:LoadGraphics()
            conchSprite:SetFrame("Idle", 0)
            conchSprite.Color = Color(1, 1, 1, 0.8)
        end)
        
        if success then
            spriteLoaded = true
            lastDeleteMode = currentDeleteMode
        end
    end
end

-- "1/2", "0/INF", "F3/20" (floor limit only) or "1/2 F3/20" (both limits)
local function usageLabel(config, roomUsage, floorUsage)
    local perRoom, perFloor = config.attemptsPerRoom or 0, config.attemptsPerFloor or 0
    local floorText = perFloor > 0 and ("F" .. floorUsage .. "/" .. perFloor) or nil
    if perRoom == 0 then return floorText or (roomUsage .. "/INF") end
    return roomUsage .. "/" .. perRoom .. (floorText and (" " .. floorText) or "")
end

-- Render room attempts counter
function MagicConch_Render:RenderRoomAttempts(mod)
    if not mod or not mod.Config then return end
    -- mc hud pose off: tools/hud_check.py captures the screen without the counter
    if mod.HideCounterForTest then return end
    
    -- Update sprite if needed
    updateSprite(mod)
    
    -- Get usage data
    local currentUsage = 0
    local lastType = nil
    
    -- Try to get usage count from mod's gameState if available
    if mod.GetCurrentRoomUsage then
        local success, usage = pcall(function() return mod.GetCurrentRoomUsage() end)
        if success then
            currentUsage = usage or 0
        end
    end
    if mod.GetCurrentRoomLastType then
        local ok, t = pcall(function() return mod.GetCurrentRoomLastType() end)
        if ok then
            lastType = t
        end
    end
    if mod.GetCurrentRoomLastResponse then
        local ok, t = pcall(function() return mod.GetCurrentRoomLastResponse() end)
        if ok then
            lastResponse = t
        end
    end
    -- No need to query state; we render if last data exists
    
    -- Fixed distances from the bottom-right corner, following HUD Offset like the pill/card slot
    local layout = MagicConch_Hud.Layout(mod.Config, Isaac.GetScreenWidth(), Isaac.GetScreenHeight(), Options.HUDOffset)
    local iconX, iconY = layout.iconX, layout.iconY
    -- Conch's Blessing reads iconX/iconY to draw over this icon
    mod.Config.iconX, mod.Config.iconY = iconX, iconY

    -- Render last result type if available (persist as long as data exists for the room)
    if lastType and lastType ~= "" then
        Isaac.RenderText(tostring(lastType), layout.typeX, layout.typeY, 0.6, 0.6, 0.6, 1)
    end
    
    -- Render Magic Conch icon (like hit counter mod)
    if spriteLoaded and conchSprite:IsLoaded() then
        conchSprite.Scale = Vector(0.5, 0.5) -- Scale down to reasonable size
        conchSprite:Render(Vector(iconX, iconY))
    end
    
    local usageText = usageLabel(mod.Config, currentUsage, mod:GetCurrentFloorUsage())

    -- Render text with faded color (R=0.6, G=0.6, B=0.6 for dimmed appearance)
    Isaac.RenderText(usageText, layout.textX, layout.textY, 0.6, 0.6, 0.6, 1)
end

function MagicConch_Render:Render(mod, displayText, displayTimer, MagicConch_Lang, fontObj)
    -- Always render room attempts counter (as requested - no toggle option)
    if not mod.Config.enabled then
        return
    end

    self:RenderRoomAttempts(mod)
    if mod and mod.Config and mod.Config.debugMode then
        local x = mod.Config.debugHudX
        local y = mod.Config.debugHudY
        local lineH = 18
        renderLine("=== MagicConch Debug ===", x, y, 255, 255, 0); y = y + lineH
        renderLine("Enabled: " .. tostring(mod.Config.enabled), x, y, 1, 1, 1); y = y + lineH
        renderLine("DisplayStyle: " .. tostring(mod.Config.displayStyle), x, y, 1, 1, 1); y = y + lineH
        renderLine("Hotkey: " .. tostring(self:HotkeyToString(mod.Config.hotkey)), x, y, 1, 1, 1); y = y + lineH
        renderLine("displayText: " .. tostring(displayText), x, y, 1, 1, 1); y = y + lineH
        renderLine("displayTimer: " .. tostring(displayTimer), x, y, 1, 1, 1); y = y + lineH
        renderLine("Language: " .. tostring(MagicConch_Lang.getLanguageTable(mod.Config).name), x, y, 1, 1, 1); y = y + lineH
        renderLine("Options.Language: " .. tostring(Options.Language), x, y, 1, 1, 1); y = y + lineH
        renderLine("fontObj.fontPath: " .. tostring(fontObj.fontPath), x, y, 1, 1, 1); y = y + lineH
    end
end

local KeyboardToString = {}
if Keyboard then
    for key, num in pairs(Keyboard) do
        local keyString = key
        local _, keyEnd = string.find(keyString, "KEY_")
        keyString = string.sub(keyString, (keyEnd) + 1)
        keyString = string.gsub(keyString, "_", " ")
        KeyboardToString[num] = keyString
    end
end

function MagicConch_Render:HotkeyToString(hotkey)
    if KeyboardToString[hotkey] then
        return KeyboardToString[hotkey]
    end
    return tostring(hotkey)
end

return MagicConch_Render
