target("EnemyAwareness", function()
    set_version("0.8.22")
    add_rules("ironman.plugin")
    add_rules("commonlibf4.plugin", {
        name = "EnemyAwareness",
        author = "AlexDickerson",
        description = "Each enemy knows only what it saw, heard or was told about where the player is"
    })
    -- never copy into a game or mod folder as a side effect of building
    set_values("commonlib.plugin.install", false)
    add_files("src/*.cpp")
    set_pcxxheader("src/pch.h")
end)

-- Who knows what has no game dependency, so it is tested without the game.
target("EnemyAwarenessTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/*.cpp")
    add_includedirs("src")
    add_tests("default")
end)
