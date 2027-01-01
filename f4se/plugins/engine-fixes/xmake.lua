add_requires("minhook v1.3.4")

target("EngineFixes", function()
    set_version("0.17.0")
    add_rules("ironman.plugin")
    add_rules("commonlibf4.plugin", {
        name = "EngineFixes",
        author = "AlexDickerson",
        description = "Small changes to the game that fit in no other plugin, each with its own switch"
    })
    -- never copy into a game or mod folder as a side effect of building
    set_values("commonlib.plugin.install", false)
    add_packages("minhook")
    add_files("src/*.cpp")
    set_pcxxheader("src/pch.h")
end)

-- Which reload event moves has no game dependency, so it is tested without the game.
target("EngineFixesTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/ReloadTimeTests.cpp")
    add_includedirs("src")
    add_tests("default")
end)

target("EngineFixesAimTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/AimSpeedTests.cpp")
    add_includedirs("src")
    add_tests("default")
end)

target("EngineCalculationsTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/rules/EngineCalculationsTests.cpp")
    add_includedirs("src", "../../shared")
    add_tests("default")
end)

target("EngineFixesBlocksTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/BlocksTests.cpp")
    add_includedirs("src")
    add_tests("default")
end)

target("EngineFixesOutfitTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/OutfitTests.cpp")
    add_includedirs("src")
    add_tests("default")
end)

target("EngineFixesViewTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/ViewRulesTests.cpp")
    add_includedirs("src")
    add_tests("default")
end)
