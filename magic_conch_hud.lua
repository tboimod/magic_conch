-- Room-attempt counter placement. Isaac draws the pill/card slot a fixed number
-- of points from the bottom-right corner at every resolution, moved inward by
-- the HUD Offset option. The usage text keeps fixed point distances from that
-- corner and follows HUD Offset the same way, so it stays just above the slot.
local Hud = {}

-- Pill/card slot shift at HUD Offset 1.0, measured in game (points left, up).
Hud.HUD_OFFSET_X, Hud.HUD_OFFSET_Y = 16, 6

-- Where a 2560x1440 window (512x288 points) drew the usage text with the former
-- fixed icon position 430,265 and HUD Offset 1.0: 72 points from the right edge,
-- 40 from the bottom. The default sits LIFT points higher, because there the
-- icon's tip touched long pocket item names (Hagalaz, Soul of Isaac) below it.
Hud.REFERENCE = { width = 512, height = 288, hudOffset = 1, textX = 440, textY = 248 }
Hud.LIFT = 2
Hud.DEFAULT_RIGHT = Hud.REFERENCE.width - Hud.REFERENCE.textX - Hud.HUD_OFFSET_X
Hud.DEFAULT_BOTTOM = Hud.REFERENCE.height - Hud.REFERENCE.textY - Hud.HUD_OFFSET_Y + Hud.LIFT

local ICON_TO_TEXT_X, ICON_TO_TEXT_Y = 10, -17
local ICON_TO_TYPE_Y = -30

local function distance(value, default)
    if type(value) == "number" and value == value and value >= 0 and value <= 1000 then return value end
    return default
end

local function round(value)
    return math.floor(value + 0.5)
end

-- Options.HUDOffset, clamped to the 0..1 range of the in-game slider.
function Hud.Offset(value)
    if type(value) ~= "number" or value ~= value then return 0 end
    return math.max(0, math.min(1, value))
end

-- Effective point distances before HUD Offset; invalid saved values use the defaults.
function Hud.Distances(config)
    return distance(config.counterRight, Hud.DEFAULT_RIGHT), distance(config.counterBottom, Hud.DEFAULT_BOTTOM)
end

-- Screen positions of the counter parts on a width x height screen (Isaac points).
function Hud.Layout(config, width, height, hudOffset)
    local right, bottom = Hud.Distances(config)
    local offset = Hud.Offset(hudOffset)
    local textX = round(width - right - Hud.HUD_OFFSET_X * offset)
    local textY = round(height - bottom - Hud.HUD_OFFSET_Y * offset)
    local iconX, iconY = textX - ICON_TO_TEXT_X, textY - ICON_TO_TEXT_Y
    return { textX = textX, textY = textY, iconX = iconX, iconY = iconY, typeX = iconX, typeY = iconY + ICON_TO_TYPE_Y }
end

-- Older saves have fixed icon coordinates (iconX/iconY, default 430,265). A
-- customized pair becomes distances that keep it where it is on this screen.
function Hud.MigrateLegacy(config, iconX, iconY)
    if type(iconX) ~= "number" or type(iconY) ~= "number" or (iconX == 430 and iconY == 265) then return end
    local offset = Hud.Offset(Options.HUDOffset)
    config.counterRight = math.max(0, Isaac.GetScreenWidth() - iconX - ICON_TO_TEXT_X - Hud.HUD_OFFSET_X * offset)
    config.counterBottom = math.max(0, Isaac.GetScreenHeight() - iconY - ICON_TO_TEXT_Y - Hud.HUD_OFFSET_Y * offset)
end

return Hud
