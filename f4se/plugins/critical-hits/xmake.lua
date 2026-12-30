target("CriticalHits", function()
    set_version("0.3.1")
    add_rules("ironman.plugin")
    add_rules("commonlibf4.plugin", {
        name = "CriticalHits",
        author = "AlexDickerson",
        description = "Any hit can be critical, by a chance from Luck, the weapon, perks and items"
    })
    -- never copy into a game or mod folder as a side effect of building
    set_values("commonlib.plugin.install", false)
    add_files("src/*.cpp")
    set_pcxxheader("src/pch.h")
end)

-- The settings and the maths have no game dependency, so they are tested without the game.
target("CriticalHitsTests", function()
    set_kind("binary")
    set_default(false)
    add_files("src/Rule.cpp", "src/Settings.cpp", "tests/*.cpp")
    add_includedirs("src")
    add_tests("default")
end)

target("CriticalEffectsTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/rules/CriticalEffectsTests.cpp")
    add_includedirs("src", "../../shared")
    add_tests("default")
end)
