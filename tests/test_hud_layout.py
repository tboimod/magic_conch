"""Counter placement, legacy migration, runtime queue and `mc hud` through the real core.

Reuses the integration fixture in test_room_usage (and its baseline checks).
Run: python tests/test_hud_layout.py  (requires lupa)
"""
from test_room_usage import lua

lua.execute(r'''
local hud, config = modules.magic_conch_hud, modules.magic_conch_config
local json = require("json")
executed, logs = {}, {}
Isaac.ExecuteCommand = function(command) executed[#executed+1] = command end
Isaac.DebugString = function(message) logs[#logs+1] = message end
Isaac.GetTextWidth = function(text) return #text * 6 end

-- Defaults reproduce the position tuned for a 2560x1440 window at HUD Offset 1.0.
local ref = hud.REFERENCE
-- 2 points above it: the icon's tip touched long pocket item names there.
assert(hud.LIFT == 2 and hud.DEFAULT_RIGHT == 56 and hud.DEFAULT_BOTTOM == 36)
local default = hud.Layout({}, ref.width, ref.height, 1)
assert(default.textX == 440 and default.textY == 246 and default.iconX == 430 and default.iconY == 263)
assert(default.typeX == 430 and default.typeY == 233)

-- Every screen keeps the same point distances from the corner, plus the slot's HUD Offset shift.
for _, settings in ipairs({{}, {counterRight=5, counterBottom=10}, {counterRight=0, counterBottom=0}}) do
    local right, bottom = hud.Distances(settings)
    for w = 320, 960, 7 do
        for _, h in ipairs({180, 240, 256, 270, 288, 300, 360, 384, 540}) do
            for _, offset in ipairs({0, 0.3, 1}) do
                local layout = hud.Layout(settings, w, h, offset)
                assert(math.abs(w - layout.textX - right - 16 * offset) <= 0.5, ("%dx%d x"):format(w, h))
                assert(math.abs(h - layout.textY - bottom - 6 * offset) <= 0.5, ("%dx%d y"):format(w, h))
                assert(layout.textX % 1 == 0 and layout.textY % 1 == 0, "text must sit on whole points")
                assert(layout.iconX == layout.textX - 10 and layout.iconY == layout.textY + 17)
            end
        end
    end
end
local five = hud.Layout({counterRight=5, counterBottom=10}, 640, 360, 0)
assert(five.textX == 635 and five.textY == 350)

-- HUD Offset is clamped like the in-game slider; unreadable values count as 0.
assert(hud.Layout({}, 480, 270, 2).textX == hud.Layout({}, 480, 270, 1).textX)
for _, bad in ipairs({0/0, "1", -1, false}) do
    assert(hud.Layout({}, 480, 270, bad).textY == hud.Layout({}, 480, 270, 0).textY)
end
assert(hud.Layout({}, 480, 270, nil).textY == 234)

-- Invalid saved distances fall back to the defaults instead of breaking the render.
for _, bad in ipairs({-1, 1001, 0/0, "5", false, {}}) do
    local right, bottom = hud.Distances({counterRight=bad, counterBottom=bad})
    assert(right == hud.DEFAULT_RIGHT and bottom == hud.DEFAULT_BOTTOM)
end

-- The real renderer follows the live screen size and HUD Offset and mirrors the icon for Conch's Blessing.
mod.Config.counterRight, mod.Config.counterBottom = hud.DEFAULT_RIGHT, hud.DEFAULT_BOTTOM
for _, offset in ipairs({1, 0, 0.5}) do
    Options.HUDOffset = offset
    for _, size in ipairs({{512, 288}, {480, 270}, {426, 240}, {640, 270}, {512, 384}}) do
        screenWidth, screenHeight = size[1], size[2]
        local before = #textDraws
        mod:OnRender()
        local usage = textDraws[#textDraws]
        local expected = hud.Layout(mod.Config, screenWidth, screenHeight, offset)
        assert(#textDraws > before and usage.text:match("^%d+/"), "usage text not drawn")
        assert(usage.x == expected.textX and usage.y == expected.textY)
        assert(screenWidth - usage.x == 56 + 16 * offset and screenHeight - usage.y == 36 + 6 * offset)
        assert(mod.Config.iconX == expected.iconX and mod.Config.iconY == expected.iconY)
    end
end
Options.HUDOffset = 1
screenWidth, screenHeight = 512, 288

-- Saved distances persist; old fixed coordinates migrate once at the current screen size and HUD Offset.
mod.Config.counterRight, mod.Config.counterBottom = 7.5, 12
config.Save(mod)
mod:OnGameStart(true)
assert(mod.Config.counterRight == 7.5 and mod.Config.counterBottom == 12)
local function legacySave(x, y)
    local blob = json.decode(saved)
    blob.config.counterRight, blob.config.counterBottom = nil, nil
    blob.config.iconX, blob.config.iconY = x, y
    saved = json.encode(blob)
end
screenWidth, screenHeight = 480, 270
legacySave(400, 200)
mod:OnGameStart(true)
mod:OnRender()
assert(textDraws[#textDraws].x == 410 and textDraws[#textDraws].y == 183, "customized legacy position moved")
assert(mod.Config.iconX == 400 and mod.Config.iconY == 200)
assert(mod.Config.counterRight == 54 and mod.Config.counterBottom == 81)
-- Load keeps in-memory values for keys a save lacks; a fresh mod load starts from defaults.
mod.Config.counterRight, mod.Config.counterBottom = hud.DEFAULT_RIGHT, hud.DEFAULT_BOTTOM
legacySave(430, 265)
mod:OnGameStart(true)
assert(mod.Config.counterRight == hud.DEFAULT_RIGHT and mod.Config.counterBottom == hud.DEFAULT_BOTTOM)
legacySave(5000, -40)
mod:OnGameStart(true)
assert(mod.Config.counterRight == 0 and mod.Config.counterBottom == 321, "migration must clamp at the edge")
mod.Config.counterRight, mod.Config.counterBottom = hud.DEFAULT_RIGHT, hud.DEFAULT_BOTTOM
config.Save(mod)
screenWidth, screenHeight = 512, 288

-- Runtime queue: lines appended after the JSON survive saves, run in order every 10 updates, then vanish.
local function poll(times) for i = 1, times do mod:OnRuntimeQueue() end end
poll(10)
local jsonBefore = saved
saved = saved .. "\n__MCQ__CMD|mc hud\r\n__MCQ__MSG|marker\n__MCQ__CMD|luamod !magic_conch_3540206030\n__MCQ__BAD\n"
mod:OnNewRoom()  -- SaveRuntime while commands are pending
assert(select(2, saved:gsub("__MCQ__", "")) == 4, "save dropped queued lines")
assert(json.decode(saved:match("^[^\n]+")).config, "JSON blob unreadable with queued lines")
config.Load(mod)
poll(9)
assert(#executed == 0, "polled before the interval")
poll(1)
assert(#executed == 2 and executed[1] == "mc hud" and executed[2] == "luamod !magic_conch_3540206030")
assert(not saved:find("__MCQ__"), "queue lines left in the save")
assert(json.decode(saved).runtime, "runtime lost while consuming the queue")
poll(10)
assert(#executed == 2, "a command ran twice")
saved = "__MCQ__CMD|mc predict 3"
poll(10)
assert(executed[3] == "mc predict 3" and saved == "{}")
config.Save(mod)
assert(json.decode(saved).config.counterRight == hud.DEFAULT_RIGHT)

-- luamod mid-run: the reloaded core restores saved settings, counts and API without a game start.
mod.Config.deleteMode, mod.Config.counterRight = true, 9.5
config.Save(mod)
mod:OnNewRoom()  -- persists room counts
local usedBefore = mod:GetCurrentRoomUsage()
assert(usedBefore > 0)
modules.magic_conch_core = nil
mod = include("magic_conch_core")
assert(mod.Config.deleteMode == true and mod.Config.counterRight == 9.5, "reload lost saved settings")
assert(mod:GetCurrentRoomUsage() == usedBefore and mod.API and mod.API.IsReady())
mod:OnGameExit()
assert(json.decode(saved).config.deleteMode == true, "exit after reload saved defaults")
mod:OnGameStart(true)
mod.Config.deleteMode, mod.Config.counterRight = false, hud.DEFAULT_RIGHT
config.Save(mod)

-- `mc hud` through the real console dispatcher: all checks pass on the live fixture.
local hudTest = modules.magic_conch_hud_test or include("magic_conch_hud_test")
mod:OnRender()
local results = hudTest.Run(mod)
assert(results.fail == 0 and results.pass == 12, ("mc hud: %d pass, %d fail"):format(results.pass, results.fail))
mod.Config.counterBottom = 20
mod:OnRender()
local covered = hudTest.Run(mod)
assert(covered.fail >= 1, "a counter over the pill/card slot must fail")
mod.Config.counterBottom = hud.DEFAULT_BOTTOM
mod.Config.counterRight = 0
mod:OnRender()
assert(hudTest.Run(mod).fail == 1, "off-screen counter must fail the live check")
mod.Config.counterRight = hud.DEFAULT_RIGHT

-- mc hud pose: pockets per scenario, counter visibility, READY after settling, exact restore.
PillColor = {PILL_BLUE_BLUE=1}
Card = {CARD_FOOL=1, CARD_GET_OUT_OF_JAIL=47, RUNE_HAGALAZ=32, CARD_SOUL_ISAAC=81}
CollectibleType = {COLLECTIBLE_POLYDACTYLY=454, COLLECTIBLE_D6=105}
ActiveSlot = {SLOT_POCKET=2}
-- One item per pocket slot; Add* pushes items down and drops what no longer fits.
local function pocketPlayer(start)
    local p = {slots={}, active=start.active or 0, charge=start.charge or 0, items={}, dropped=0, poolKept=true}
    for i = 0, 3 do p.slots[i] = {card=start.cards and start.cards[i+1] or 0, pill=start.pills and start.pills[i+1] or 0} end
    for id, n in pairs(start.items or {}) do p.items[id] = n end
    local function capacity() return 1 + (p.items[454] or 0) end
    local function push(item)
        for i = 3, 1, -1 do p.slots[i] = p.slots[i-1] end
        p.slots[0] = item
        for i = capacity(), 3 do
            if p.slots[i].card ~= 0 or p.slots[i].pill ~= 0 then p.dropped = p.dropped + 1 end
            p.slots[i] = {card=0, pill=0}
        end
    end
    function p:GetCard(slot) return self.slots[slot].card end
    function p:GetPill(slot) return self.slots[slot].pill end
    function p:SetCard(slot, id) self.slots[slot] = {card=id, pill=id == 0 and self.slots[slot].pill or 0} end
    function p:SetPill(slot, id) self.slots[slot] = {pill=id, card=id == 0 and self.slots[slot].card or 0} end
    function p:AddCard(id) push({card=id, pill=0}) end
    function p:AddPill(id) push({card=0, pill=id}) end
    function p:GetActiveItem(slot) assert(slot == 2); return self.active end
    -- Like the game, an emptied pocket slot keeps reporting its last charge.
    function p:GetActiveCharge(slot) assert(slot == 2); return self.charge end
    function p:SetActiveCharge(charge, slot) assert(slot == 2); self.charge = charge end
    function p:SetPocketActiveItem(id, slot, keepInPools)
        assert(slot == 2 and keepInPools == true, "test must not remove items from pools")
        self.active, self.charge = id, 6
    end
    function p:GetCollectibleNum(id) return self.items[id] or 0 end
    function p:HasCollectible(id) return (self.items[id] or 0) > 0 end
    function p:AddCollectible(id, charge, consumables)
        assert(consumables == false, "Polydactyly must not drop consumables")
        self.items[id] = (self.items[id] or 0) + 1
    end
    function p:RemoveCollectible(id, ignore, slot)
        if slot == 2 then assert(self.active == id); self.active = 0; return end
        self.items[id] = self.items[id] - 1
    end
    return p
end
local hooks = {}
local poseTest = include("magic_conch_hud_test")  -- fresh instance: installs its callbacks on first pose
local realAddCallback = mod.AddCallback
mod.AddCallback = function(_, id, fn) hooks[id] = hooks[id] or {}; table.insert(hooks[id], fn) end
local function update() for _, fn in ipairs(hooks[ModCallbacks.MC_POST_UPDATE] or {}) do fn() end end
local function lastLog() return logs[#logs] end
local function command(...) poseTest.Command(mod, {"hud", "pose", ...}) end

for _, start in ipairs({
    {cards={47, 0, 0, 0}, pills={0, 0, 0, 0}},
    {cards={0, 0, 0, 0}, pills={3, 0, 0, 0}, active=105, charge=4},      -- Tainted Isaac style pocket D6
    {cards={1, 0, 0, 0}, pills={0, 5, 0, 0}, items={[454]=1}},           -- already has Polydactyly
}) do
    testPlayer = pocketPlayer(start)
    local function snapshot()
        local held = testPlayer.active ~= 0
        local s = {active=testPlayer.active, charge=held and testPlayer:GetActiveCharge(2) or 0, poly=testPlayer:GetCollectibleNum(454)}
        for i = 0, 3 do s[#s+1] = testPlayer:GetCard(i) .. "/" .. testPlayer:GetPill(i) end
        return table.concat(s, " ", 1, 4) .. " " .. s.active .. " " .. s.charge .. " " .. s.poly
    end
    local before = snapshot()
    local expect = {
        empty={cards={}, pills={}}, pill={pills={1}}, card={cards={1}}, long_card={cards={47}}, rune={cards={32}},
        soul={cards={81}}, two_pockets={cards={47}, pills={1}}, pocket_active={active=105},
    }
    for _, name in ipairs({"empty", "pill", "card", "long_card", "rune", "soul", "two_pockets", "pocket_active", "empty"}) do
        for _, visibility in ipairs({"off", "on"}) do
            local seq = name .. visibility
            command(seq, name, visibility)
            assert(mod.HideCounterForTest == (visibility == "off"))
            update(); update()
            assert(not lastLog():find("POSE " .. seq, 1, true), "READY before the HUD settled")
            update()
            assert(lastLog():find("POSE " .. seq .. " " .. name .. " " .. visibility .. " READY screen 512x288 hud 1.00", 1, true), lastLog())
            local want = expect[name]
            assert(testPlayer:GetCard(0) == (want.cards and want.cards[1] or 0))
            assert(testPlayer:GetPill(want.cards and want.cards[1] and 1 or 0) == (want.pills and want.pills[1] or 0))
            assert(testPlayer.active == (want.active or 0))
            assert(testPlayer:HasCollectible(454) == (name == "two_pockets" or (start.items or {})[454] == 1))
            assert(testPlayer.dropped == 0, "a pose dropped a pickup")
        end
    end
    -- Rendering is skipped while hidden, so Config.iconX/iconY keep the last drawn values.
    command("hide", "card", "off"); update(); update(); update()
    local drawsBefore = #textDraws
    mod:OnRender()
    assert(#textDraws == drawsBefore, "counter drawn while hidden")
    command("done", "restore")
    assert(lastLog():find("POSE done restore READY PASS", 1, true), lastLog())
    assert(snapshot() == before, before .. " vs " .. snapshot())
    assert(not mod.HideCounterForTest)
    mod:OnRender()
    assert(#textDraws > drawsBefore, "counter not shown after restore")
end
-- Leaving the run mid-pose puts the pockets back before the run is saved; bad input changes nothing.
testPlayer = pocketPlayer({cards={1, 0, 0, 0}, pills={0, 0, 0, 0}})
command("x", "two_pockets", "off")
for _, fn in ipairs(hooks[ModCallbacks.MC_PRE_GAME_EXIT]) do fn() end
assert(testPlayer:GetCard(0) == 1 and testPlayer:GetPill(0) == 0 and not testPlayer:HasCollectible(454))
assert(not mod.HideCounterForTest)
for _, bad in ipairs({{"y", "nope", "on"}, {"y", "card", "maybe"}, {"y", "card"}}) do
    command(table.unpack(bad))
    assert(lastLog():find("Usage", 1, true) and testPlayer:GetCard(0) == 1 and not mod.HideCounterForTest)
end
activeRun = false
command("z", "card", "on")
assert(lastLog():find("POSE z FAIL", 1, true))
activeRun = true
command("r", "restore")
assert(lastLog():find("POSE r restore READY PASS: nothing to restore", 1, true))
mod.AddCallback = realAddCallback
testPlayer = nil
''')
print("PASS: 2560x1440 defaults, same corner distances on 828 screen sizes x 3 settings x 3 HUD offsets, whole points, invalid value fallback")
print("PASS: real renderer follows the live screen size and HUD Offset and mirrors Config.iconX/iconY")
print("PASS: distances persist; legacy custom coordinates migrate once (clamped), legacy defaults keep new defaults")
print("PASS: runtime queue survives saves, polls every 10 updates, runs in order once, keeps the JSON intact")
print("PASS: luamod mid-run restores saved settings, counts and API; exiting afterwards keeps the saved settings")
print("PASS: mc hud checks pass on the fixture and fail an off-screen counter or one over the pill/card slot")
print("PASS: mc hud pose sets every pocket scenario without drops or pool changes, hides/shows the counter, "
      "reports READY after 3 updates, restores pockets/pocket active/charge/Polydactyly exactly (also on exit)")
