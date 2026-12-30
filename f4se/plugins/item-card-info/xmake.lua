target("ItemCardInfo", function()
    set_version("0.12.0")
    add_rules("ironman.plugin")
    add_rules("commonlibf4.plugin", {
        name = "ItemCardInfo",
        author = "AlexDickerson",
        description = "Shows power armor requirements, ammo effects, damage thresholds and mod authors"
    })
    -- never copy into a game or mod folder as a side effect of building
    set_values("commonlib.plugin.install", false)
    add_files("src/*.cpp")
    add_includedirs("include", "../derived-stats/include", "../gun-noise/include", "../weapon-strength/include")
    set_pcxxheader("src/pch.h")
end)

-- The text of the rows has no game dependency, so it is tested without the game.
target("ItemCardInfoTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/*.cpp")
    add_includedirs("src", "../../shared")
    add_tests("default")
end)

target("CardValuesTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/rules/CardValuesTests.cpp")
    add_includedirs("src", "../../shared")
    add_tests("default")
end)
