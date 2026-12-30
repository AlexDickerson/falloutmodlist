target("SlideLock", function()
    set_version("0.1.3")
    add_rules("ironman.plugin")
    add_rules("commonlibf4.plugin", {
        name = "SlideLock",
        author = "AlexDickerson",
        description = "Holds the slide or bolt back when the magazine is empty"
    })
    -- never copy into a game or mod folder as a side effect of building
    set_values("commonlib.plugin.install", false)
    add_files("src/*.cpp")
    set_pcxxheader("src/pch.h")
end)

-- The rules and the list of guns have no game dependency, so they are tested without the game.
target("SlideLockTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/*.cpp")
    add_includedirs("src")
    add_tests("default")
end)
