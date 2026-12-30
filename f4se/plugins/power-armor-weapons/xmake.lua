target("PowerArmorWeapons", function()
    set_version("0.3.1")
    add_rules("ironman.plugin")
    add_rules("commonlibf4.plugin", {
        name = "PowerArmorWeapons",
        author = "AlexDickerson",
        description = "Heavy weapons need power armor and small guns can't be used in it, for the player and human NPCs"
    })
    -- never copy into a game or mod folder as a side effect of building
    set_values("commonlib.plugin.install", false)
    add_files("src/*.cpp")
    set_pcxxheader("src/pch.h")
end)

-- The list of small guns has no game dependency, so it is tested without the game.
target("PowerArmorWeaponsTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/*.cpp")
    add_includedirs("src", "../../shared")
    -- Resolve shipped lists from the absolute test source path regardless of the test runner's working directory.
    add_cxxflags("/FC", {force = true})
    add_tests("default")
end)

target("ArmorRulesTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/rules/ArmorRulesTests.cpp")
    add_includedirs("src", "../../shared")
    add_tests("default")
end)
