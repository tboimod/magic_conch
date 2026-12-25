-- Stateless, room-and-counter keyed PRNG. No global or game RNG is consumed.
-- SplitMix64 mixer: Sebastiano Vigna, public domain (2015).
-- https://prng.di.unimi.it/splitmix64.c
local Random = { VERSION = 2, TYPE_DOMAIN = 0x54595045, TEXT_DOMAIN = 0x54455854 }
local FIELDS = { "startSeed", "stage", "stageType", "dimension", "roomIndex", "roomListIndex",
    "spawnSeed", "decorationSeed", "usageCount" }

local function integer(value) return math.tointeger(value) or 0 end

-- A 64-bit word is a high and a low unsigned 32-bit half, worked on with plain
-- arithmetic. REPENTOGON 2.0 runs mods on LuaJIT, whose numbers are doubles:
-- 64-bit integer operators there lost every bit, each key became 0 and each
-- answer the first positive one. Every step below stays under 2^53, so it gives
-- the same bits there and on the game's own Lua 5.3.
local WORD, HALF = 4294967296, 65536
local floor = math.floor
local STEP_HI, STEP_LO = 0x9e3779b9, 0x7f4a7c15

-- XOR of two bytes, looked up in a table built once: XOR[a * 256 + b].
local XOR = {}
for a = 0, 255 do
    for b = 0, 255 do
        local x, y, bit, out = a, b, 1, 0
        for _ = 1, 8 do
            if x % 2 ~= y % 2 then out = out + bit end
            x, y, bit = floor(x / 2), floor(y / 2), bit * 2
        end
        XOR[a * 256 + b] = out
    end
end

-- Byte by byte; dividing after the remainder is taken off needs no floor.
local function xor(a, b)
    local a0, b0 = a % 256, b % 256
    a, b = (a - a0) / 256, (b - b0) / 256
    local a1, b1 = a % 256, b % 256
    a, b = (a - a1) / 256, (b - b1) / 256
    local a2, b2 = a % 256, b % 256
    a, b = (a - a2) / 256, (b - b2) / 256
    return ((XOR[a * 256 + b] * 256 + XOR[a2 * 256 + b2]) * 256 + XOR[a1 * 256 + b1]) * 256 + XOR[a0 * 256 + b0]
end

local function add(ahi, alo, bhi, blo)
    local lo = alo + blo
    return (ahi + bhi + floor(lo / WORD)) % WORD, lo % WORD
end

-- The low 64 bits of a product, from 16-bit limbs.
local function mul(ahi, alo, bhi, blo)
    local a0, a2, b0, b2 = alo % HALF, ahi % HALF, blo % HALF, bhi % HALF
    local a1, a3, b1, b3 = (alo - a0) / HALF, (ahi - a2) / HALF, (blo - b0) / HALF, (bhi - b2) / HALF
    local c0 = a0 * b0
    local r0 = c0 % HALF
    local c1 = (c0 - r0) / HALF + a0 * b1 + a1 * b0
    local r1 = c1 % HALF
    local c2 = (c1 - r1) / HALF + a0 * b2 + a1 * b1 + a2 * b0
    local r2 = c2 % HALF
    local c3 = (c2 - r2) / HALF + a0 * b3 + a1 * b2 + a2 * b1 + a3 * b0
    return (c3 % HALF) * HALF + r2, r1 * HALF + r0
end

-- value ~ (value >> bits); `unit` is 2^bits and `rest` 2^(32 - bits).
local function xorshift(hi, lo, unit, rest)
    local low = hi % unit
    return xor(hi, (hi - low) / unit), xor(lo, low * rest + (lo - lo % unit) / unit)
end

local function mix(hi, lo)
    hi, lo = xorshift(hi, lo, 1073741824, 4) -- 30
    hi, lo = mul(hi, lo, 0xbf58476d, 0x1ce4e5b9)
    hi, lo = xorshift(hi, lo, 134217728, 32) -- 27
    hi, lo = mul(hi, lo, 0x94d049bb, 0x133111eb)
    return xorshift(hi, lo, 2147483648, 2) -- 31
end

function Random.Key(context)
    -- Fold each field in order: room+1/use=0 cannot alias room/use=1 by addition.
    local hi, lo = 0x4d414749, 0x434f4e32 -- domain/version: MAGICON2
    for _, field in ipairs(FIELDS) do
        local value = integer(context[field])
        local fhi, flo = mix(add(floor(value / WORD) % WORD, value % WORD, STEP_HI, STEP_LO))
        hi, lo = mix(xor(hi, fhi), xor(lo, flo))
    end
    return { hi = hi, lo = lo }
end

function Random.Bounded(key, domain, maximum)
    assert(math.tointeger(maximum) and maximum >= 1 and maximum <= WORD, "invalid random bound")
    -- Rejection removes the modulo bias for totals not dividing 2^32.
    local limit = WORD - (WORD % maximum)
    local hi, lo = key.hi, xor(key.lo, domain)
    while true do
        hi, lo = add(hi, lo, STEP_HI, STEP_LO)
        local word = mix(hi, lo) -- the high half
        if word < limit then return math.tointeger(word % maximum) end
    end
end

function Random.Weights(config)
    local weights = config and config.chances
    if type(weights) ~= "table" then weights = nil end
    local pos, neu, neg = weights and weights.positive, weights and weights.neutral, weights and weights.negative
    local function valid(n) return type(n) == "number" and math.tointeger(n) and n >= 0 and n <= 1000000 end
    if not (valid(pos) and valid(neu) and valid(neg)) or pos + neu + neg == 0 then
        return 40, 20, 40 -- Invalid saved/external settings fall back to the documented default.
    end
    return math.tointeger(pos), math.tointeger(neu), math.tointeger(neg)
end

function Random.Capture(descriptor)
    local game = Game()
    local level, room = game:GetLevel(), game:GetRoom()
    local desc = descriptor or level:GetCurrentRoomDesc()
    -- Use one canonical index for multi-tile rooms and descriptor snapshots.
    local index = desc.SafeGridIndex
    local dimension = -1
    for candidateDimension = 0, 2 do
        local candidate = level:GetRoomByIdx(index, candidateDimension)
        if candidate.Data and candidate.ListIndex == desc.ListIndex then dimension = candidateDimension; break end
    end
    return { startSeed = game:GetSeeds():GetStartSeed(), stage = level:GetStage(), stageType = level:GetStageType(),
        dimension = dimension, roomIndex = index, roomListIndex = desc.ListIndex,
        spawnSeed = descriptor and desc.SpawnSeed or room:GetSpawnSeed(),
        decorationSeed = descriptor and desc.DecorationSeed or room:GetDecorationSeed(), usageCount = 0,
        legacyRoomIndex = descriptor and index or level:GetCurrentRoomIndex() }
end

function Random.RoomKey(context)
    -- ListIndex distinguishes descriptor identities, including separate dimensions.
    -- Exclude usageCount: this identifies the room that owns the counter.
    local parts = { "v2" }
    for i = 1, #FIELDS - 1 do parts[#parts + 1] = tostring(integer(context[FIELDS[i]])) end
    return table.concat(parts, "_")
end

-- One visit of a floor owns one counter: a rerolled floor (Forget Me Now) gets a new
-- stage seed, and the ascent walks the same stages a second time.
function Random.FloorKey()
    local level, seeds = Game():GetLevel(), Game():GetSeeds()
    local stage = level:GetStage()
    return table.concat({ "f1", integer(seeds:GetStartSeed()), stage, level:GetStageType(),
        integer(seeds:GetStageSeed(stage)), level:IsAscent() and 1 or 0 }, "_")
end

function Random.LegacyRoomKey(context)
    return table.concat({ context.stage, context.stageType, context.legacyRoomIndex or context.roomIndex,
        context.decorationSeed, context.spawnSeed }, "_")
end

return Random
