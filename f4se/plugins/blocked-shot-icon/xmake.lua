target("BlockedShotIcon", function()
    set_version("0.2.0")
    add_rules("ironman.plugin")
    add_rules("commonlibf4.plugin", {
        name = "BlockedShotIcon",
        author = "AlexDickerson",
        description = "A shield next to the enemy health bar shows when armor stopped your shot"
    })
    -- never copy into a game or mod folder as a side effect of building
    set_values("commonlib.plugin.install", false)
    add_files("src/*.cpp")
    add_includedirs("../damage-threshold/include")
    set_pcxxheader("src/pch.h")
end)

-- Which icon a hit gets has no game dependency, so it is tested without the game.
target("BlockedShotIconTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/*.cpp")
    add_includedirs("src")
    add_tests("default")
end)
