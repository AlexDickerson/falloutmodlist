target("IronManMemories", function()
    set_version("0.2.2")
    add_rules("ironman.plugin")
    add_rules("commonlibf4.plugin", {
        name = "IronManMemories",
        author = "AlexDickerson",
        description = "Plays a prepared save as a memory and comes back to the player's own game"
    })
    -- never copy into a game or mod folder as a side effect of building
    set_values("commonlib.plugin.install", false)
    add_files("src/*.cpp")
    set_pcxxheader("src/pch.h")
end)

-- The order of the steps and reading a save's plugin list have no game dependency, so they are tested without the game.
target("IronManMemoriesTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/*.cpp")
    add_includedirs("src")
    add_tests("default")
end)

target("MemoryInputTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/rules/MemoryInputTests.cpp")
    add_includedirs("src", "../../shared")
    add_tests("default")
end)
