"""LuaJIT as REPENTOGON 2.0 gives it to mods: every number a double, Lua 5.3's
math.tointeger and utf8.len filled in. A 64-bit integer operator in a mod file is a syntax
error here; in the game it silently lost every bit and each answer was positive.
"""
from lupa.luajit21 import LuaRuntime


def runtime():
    lua = LuaRuntime(unpack_returned_tuples=True)
    lua.execute(r'''
        math.tointeger = math.tointeger or function(value)
            value = tonumber(value)
            if value and value == math.floor(value) and value - value == 0 then return value end
        end
        utf8 = utf8 or { len = function(text) return select(2, text:gsub('[^\128-\191]', '')) end }''')
    return lua
