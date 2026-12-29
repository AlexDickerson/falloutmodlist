add_requires("minhook v1.3.4")

target("AreaCells", function()
    set_version("0.2.0")
    add_rules("ironman.plugin")
    add_rules("commonlibf4.plugin", {
        name = "AreaCells",
        author = "AlexDickerson",
        description = "Test: loads every cell of the player's area and no others"
    })
    -- never copy into a game or mod folder as a side effect of building
    set_values("commonlib.plugin.install", false)
    add_packages("minhook")
    add_files("src/*.cpp")
    set_pcxxheader("src/pch.h")
end)

-- The lists have no game dependency, so they are tested without the game.
target("AreaCellsTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/*.cpp")
    add_includedirs("src")
    add_tests("default")
end)
