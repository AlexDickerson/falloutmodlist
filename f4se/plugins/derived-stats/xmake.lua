target("DerivedStats", function()
    set_version("0.4.1")
    add_rules("ironman.plugin")
    add_rules("commonlibf4.plugin", {
        name = "DerivedStats",
        author = "AlexDickerson",
        description = "Ties more of the player's stats to SPECIAL"
    })
    -- never copy into a game or mod folder as a side effect of building
    set_values("commonlib.plugin.install", false)
    add_files("src/*.cpp")
    add_includedirs("include")
    set_pcxxheader("src/pch.h")
end)

-- The formulas have no game dependency, so they are tested without the game.
target("DerivedStatsTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/*.cpp")
    add_includedirs("src")
    add_tests("default")
end)

target("StatLimitsTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/rules/StatLimitsTests.cpp")
    add_includedirs("src", "../../shared")
    add_tests("default")
end)
