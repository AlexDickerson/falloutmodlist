target("EngineFixes", function()
    set_version("0.1.0")
    add_rules("ironman.plugin")
    add_rules("commonlibf4.plugin", {
        name = "EngineFixes",
        author = "AlexDickerson",
        description = "Small changes to the game that fit in no other plugin, each with its own switch"
    })
    -- never copy into a game or mod folder as a side effect of building
    set_values("commonlib.plugin.install", false)
    add_files("src/*.cpp")
    set_pcxxheader("src/pch.h")
end)
