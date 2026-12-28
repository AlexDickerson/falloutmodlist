target("ReloadRounds", function()
    set_version("0.2.1")
    add_rules("ironman.plugin")
    add_rules("commonlibf4.plugin", {
        name = "ReloadRounds",
        author = "AlexDickerson",
        description = "The Model 1895's partial reload shows as many rounds going in as are missing"
    })
    -- never copy into a game or mod folder as a side effect of building
    set_values("commonlib.plugin.install", false)
    add_files("src/*.cpp")
    set_pcxxheader("src/pch.h")
end)

-- When to cut an animation has no game dependency, so it is tested without the game.
target("ReloadRoundsTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/*.cpp")
    add_includedirs("src")
    add_tests("default")
end)
