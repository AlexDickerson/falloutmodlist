target("DistantGunfire", function()
    set_version("0.1.0")
    add_rules("ironman.plugin")
    add_rules("commonlibf4.plugin", {
        name = "DistantGunfire",
        author = "AlexDickerson",
        description = "Rapid gunfire far away keeps its full volume when sound takes time to travel"
    })
    -- never copy into a game or mod folder as a side effect of building
    set_values("commonlib.plugin.install", false)
    add_files("src/*.cpp")
    set_pcxxheader("src/pch.h")
end)
