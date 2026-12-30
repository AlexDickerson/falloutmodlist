target("FieldHUD", function()
    set_version("0.9.1")
    add_rules("ironman.plugin")
    add_rules("commonlibf4.plugin", {
        name = "FieldHUD",
        author = "AlexDickerson",
        description = "Our own look for the HUD, drawn inside the game's HUD. So far the ammo counter, health, radiation, action points, messages, prompts and quick loot"
    })
    -- never copy into a game or mod folder as a side effect of building
    set_values("commonlib.plugin.install", false)
    add_files("src/*.cpp")
    set_pcxxheader("src/pch.h")
end)

-- Outlines and wording have no game dependency, so they are tested without the game.
target("FieldHUDTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/*.cpp")
    add_includedirs("src")
    add_tests("default")
end)

target("HudValuesTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/rules/HudValuesTests.cpp")
    add_includedirs("src", "../../shared")
    add_tests("default")
end)
