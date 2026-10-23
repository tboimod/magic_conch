-- Opt-in checks for the room-attempt counter.
--   conch hud: reports where the counter is drawn on the live screen and checks it
--     against the pill/card slot across screen sizes and HUD Offset values.
--     Changes nothing.
--   conch hud pose <seq> <scenario> <on|off> | conch hud pose <seq> restore: puts test
--     items in the pockets and shows or hides the counter, then logs READY so
--     tools/hud_check.py can capture the screen and compare pixels. The first
--     pose saves the player's pockets; restore (or leaving the run) puts them back.
local Hud = include("magic_conch_hud")
local HudTest = {}
local PREFIX = "[MC HUD TEST] "

-- Pocket contents per pose, built on use. Pills are added first, so a card is the
-- primary item when both are held.
local function scenario(name)
    return ({
        empty = {},
        pill = { pills = { PillColor.PILL_BLUE_BLUE } },
        card = { cards = { Card.CARD_FOOL } },
        long_card = { cards = { Card.CARD_GET_OUT_OF_JAIL } },
        rune = { cards = { Card.RUNE_HAGALAZ } },
        soul = { cards = { Card.CARD_SOUL_ISAAC } },
        two_pockets = { polydactyly = true, pills = { PillColor.PILL_BLUE_BLUE }, cards = { Card.CARD_GET_OUT_OF_JAIL } },
        pocket_active = { active = CollectibleType.COLLECTIBLE_D6 },
    })[name]
end
local SETTLE_UPDATES = 3
local POCKET_SLOTS = 4

-- Isaac screen sizes in points, measured for windows of 1920x1080 (and 3840x2160),
-- 2560x1440, 1280x720, 1366x768, 1600x900, 1024x768, 1920x1200 and 2560x1080.
local SIZES = {
    { 480, 270 }, { 512, 288 }, { 426, 240 }, { 455, 256 }, { 533, 300 }, { 512, 384 }, { 480, 300 }, { 640, 270 },
}
local OFFSETS = { 0, 0.5, 1 }
-- Measured at HUD Offset 0: a held card's icon and long item names (Hagalaz, Soul
-- of Isaac) reach 22 points above the bottom edge (a pill 20). Below the counter
-- text's top, its glyphs end 10 points down and the conch icon's tip 13.
local SLOT_TOP, TEXT_BOTTOM, ICON_BOTTOM = 22, 10, 13

local function log(message)
    Isaac.DebugString(PREFIX .. message)
    Isaac.ConsoleOutput(PREFIX .. message .. "\n")
end

-- Points between the counter's lowest pixels and the top of the pill/card slot (negative = overlap).
local function slotGap(layout, height, offset)
    return (height - SLOT_TOP - Hud.HUD_OFFSET_Y * offset) - (layout.textY + ICON_BOTTOM)
end

function HudTest.Run(mod)
    local config, results = mod.Config, { pass = 0, fail = 0 }
    local function check(label, passed, detail)
        local key = passed and "pass" or "fail"
        results[key] = results[key] + 1
        log(string.format("%s %s: %s", passed and "PASS" or "FAIL", label, detail))
    end
    local right, bottom = Hud.Distances(config)
    local width, height = Isaac.GetScreenWidth(), Isaac.GetScreenHeight()
    local offset = Hud.Offset(Options.HUDOffset)
    log(string.format("START: screen %gx%g points, HUD Offset %.2f, counter %g from right, %g from bottom (+ HUD Offset)",
        width, height, offset, right, bottom))

    -- Same point distances from the corner everywhere, within whole-point rounding.
    for _, size in ipairs(SIZES) do
        local w, h = size[1], size[2]
        local details, passed = {}, true
        for _, hud in ipairs(OFFSETS) do
            local layout = Hud.Layout(config, w, h, hud)
            local dx = w - layout.textX - Hud.HUD_OFFSET_X * hud
            local dy = h - layout.textY - Hud.HUD_OFFSET_Y * hud
            local gap = slotGap(layout, h, hud)
            passed = passed and math.abs(dx - right) <= 0.5 and math.abs(dy - bottom) <= 0.5 and gap >= 0
            details[#details + 1] = string.format("HUD %.1f text %d,%d gap %g", hud, layout.textX, layout.textY, gap)
        end
        check(string.format("%dx%d", w, h), passed, table.concat(details, "; "))
    end

    local ref = Hud.REFERENCE
    local default = Hud.Layout({}, ref.width, ref.height, ref.hudOffset)
    local wantY = ref.textY - Hud.LIFT
    check("defaults sit just above the 2560x1440 position",
        default.textX == ref.textX and default.textY == wantY and default.iconX == 430 and default.iconY == wantY + 17,
        string.format("text %d,%d icon %d,%d, want text %d,%d icon 430,%d",
            default.textX, default.textY, default.iconX, default.iconY, ref.textX, wantY, wantY + 17))

    local live = Hud.Layout(config, width, height, offset)
    local textWidth = Isaac.GetTextWidth("99/INF")
    check("live counter inside the screen",
        live.textX >= 0 and live.textX + textWidth <= width and live.typeY >= 0 and live.textY + TEXT_BOTTOM <= height,
        string.format("text %d..%d of %g, type label y %d, text y %d of %g",
            live.textX, live.textX + textWidth, width, live.typeY, live.textY, height))
    local gap = slotGap(live, height, offset)
    check("live counter clears the pill/card slot", gap >= 0, string.format("%g points above the slot", gap))
    check("Config.iconX/iconY follow the drawn icon", config.iconX == live.iconX and config.iconY == live.iconY,
        string.format("config %s,%s, drawn %d,%d", tostring(config.iconX), tostring(config.iconY), live.iconX, live.iconY))

    log(string.format("LOOK: usage text top-left at %d,%d = %g points from right, %g from bottom; just above the pill/card slot",
        live.textX, live.textY, width - live.textX, height - live.textY))
    log(string.format("END: %d PASS, %d FAIL", results.pass, results.fail))
    return results
end

-- Pose state: the player's pockets before the first pose, the applied scenario,
-- whether the bench added Polydactyly, and the pose waiting to report READY.
local saved, current, addedPolydactyly, pending, installed

local function pocketState(player)
    local state = {
        cards = {}, pills = {},
        active = player:GetActiveItem(ActiveSlot.SLOT_POCKET),
        charge = player:GetActiveCharge(ActiveSlot.SLOT_POCKET),
        polydactyly = player:GetCollectibleNum(CollectibleType.COLLECTIBLE_POLYDACTYLY),
    }
    for slot = 0, POCKET_SLOTS - 1 do
        state.cards[slot + 1], state.pills[slot + 1] = player:GetCard(slot), player:GetPill(slot)
    end
    return state
end

local function describe(state)
    -- An emptied pocket slot keeps reporting its last charge; only a held item's charge counts.
    local charge = state.active ~= 0 and state.charge or 0
    return string.format("cards %s pills %s active %d charge %d polydactyly %d", table.concat(state.cards, ","),
        table.concat(state.pills, ","), state.active, charge, state.polydactyly)
end

local function setPocketActive(player, item, charge)
    local held = player:GetActiveItem(ActiveSlot.SLOT_POCKET)
    if held ~= item and held ~= 0 then player:RemoveCollectible(held, false, ActiveSlot.SLOT_POCKET) end
    if held ~= item and item ~= 0 then player:SetPocketActiveItem(item, ActiveSlot.SLOT_POCKET, true) end
    if item ~= 0 and charge then player:SetActiveCharge(charge, ActiveSlot.SLOT_POCKET) end
end

local function setPolydactyly(player, wanted)
    local item = CollectibleType.COLLECTIBLE_POLYDACTYLY
    if wanted and not player:HasCollectible(item) then
        player:AddCollectible(item, 0, false) -- no consumable drop
        addedPolydactyly = true
    elseif not wanted and addedPolydactyly then
        player:RemoveCollectible(item)
        addedPolydactyly = false
    end
end

local function clearConsumables(player)
    for slot = 0, POCKET_SLOTS - 1 do
        player:SetCard(slot, 0)
        player:SetPill(slot, 0)
    end
end

local function apply(player, pose)
    clearConsumables(player)
    setPocketActive(player, pose.active or 0)
    setPolydactyly(player, pose.polydactyly)
    for _, pill in ipairs(pose.pills or {}) do player:AddPill(pill) end
    for _, card in ipairs(pose.cards or {}) do player:AddCard(card) end
end

-- Puts the saved pockets back; returns whether the live state matches them.
local function restore(mod, player)
    mod.HideCounterForTest = false
    local before = saved
    saved, current, pending = nil, nil, nil
    if not before then return true, "nothing to restore" end
    clearConsumables(player)
    setPolydactyly(player, false)
    setPocketActive(player, before.active, before.charge)
    for slot = 0, POCKET_SLOTS - 1 do
        player:SetCard(slot, before.cards[slot + 1])
        player:SetPill(slot, before.pills[slot + 1])
    end
    local after, want = describe(pocketState(player)), describe(before)
    if after == want then return true, after end
    return false, after .. " (saved: " .. want .. ")"
end

local function tick(mod)
    if not pending then return end
    pending.updates = pending.updates - 1
    if pending.updates > 0 then return end
    local width, height, offset = Isaac.GetScreenWidth(), Isaac.GetScreenHeight(), Hud.Offset(Options.HUDOffset)
    local layout = Hud.Layout(mod.Config, width, height, offset)
    log(string.format("POSE %s %s %s READY screen %gx%g hud %.2f text %d,%d icon %d,%d %s", pending.seq, pending.name,
        pending.visibility, width, height, offset, layout.textX, layout.textY, layout.iconX, layout.iconY,
        describe(pocketState(Isaac.GetPlayer(0)))))
    pending = nil
end

local function install(mod)
    if installed then return end
    installed = true
    mod:AddCallback(ModCallbacks.MC_POST_UPDATE, function() tick(mod) end)
    -- Leaving the run while posed: put the pockets back before the run is saved.
    mod:AddCallback(ModCallbacks.MC_PRE_GAME_EXIT, function()
        if saved then restore(mod, Isaac.GetPlayer(0)) end
    end)
end

function HudTest.Pose(mod, seq, name, visibility)
    install(mod)
    if Game():GetNumPlayers() == 0 then log("POSE " .. tostring(seq) .. " FAIL: start or continue a run first"); return end
    local player = Isaac.GetPlayer(0)
    if name == "restore" then
        local ok, state = restore(mod, player)
        log(string.format("POSE %s restore READY %s: %s", seq, ok and "PASS" or "FAIL", state))
        return
    end
    local pose = scenario(name)
    if not pose or (visibility ~= "on" and visibility ~= "off") then
        log("Usage: conch hud pose <seq> <empty|pill|card|long_card|rune|soul|two_pockets|pocket_active> <on|off> | conch hud pose <seq> restore")
        return
    end
    saved = saved or pocketState(player)
    if current ~= name then
        apply(player, pose)
        current = name
    end
    mod.HideCounterForTest = visibility == "off"
    pending = { seq = seq, name = name, visibility = visibility, updates = SETTLE_UPDATES }
end

function HudTest.Command(mod, args)
    if #args == 1 then return HudTest.Run(mod) end
    if args[2] == "pose" and #args >= 4 and #args <= 5 then return HudTest.Pose(mod, args[3], args[4], args[5]) end
    log("Usage: conch hud | conch hud pose <seq> <scenario> <on|off> | conch hud pose <seq> restore")
end

return HudTest
