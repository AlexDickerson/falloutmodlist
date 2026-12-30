target("MagazineWindows", function()
    set_version("0.1.0")
    add_rules("ironman.plugin")
    add_rules("commonlibf4.plugin", {
        name = "MagazineWindows",
        author = "AlexDickerson",
        description = "Magazines with a window empty as their gun is fired"
    })
    -- never copy into a game or mod folder as a side effect of building
    set_values("commonlib.plugin.install", false)
    add_files("src/*.cpp")
    set_pcxxheader("src/pch.h")
end)

-- The data file and the counts have no game dependency, so they are tested without the game.
target("MagazineWindowsTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/*.cpp")
    add_includedirs("src")
    add_tests("default")
end)
