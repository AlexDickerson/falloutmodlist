target("WorldColors", function()
    set_version("0.1.0")
    add_rules("ironman.plugin")
    add_rules("commonlibf4.plugin", {
        name = "WorldColors",
        author = "AlexDickerson",
        description = "Tones down loud colors of listed textures while they load"
    })
    -- never copy into a game or mod folder as a side effect of building
    set_values("commonlib.plugin.install", false)
    add_files("src/*.cpp")
    set_pcxxheader("src/pch.h")
end)

-- The color math and the list have no game dependency, so they are tested without the game.
target("WorldColorsTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/*.cpp")
    add_includedirs("src")
    add_tests("default")
end)
