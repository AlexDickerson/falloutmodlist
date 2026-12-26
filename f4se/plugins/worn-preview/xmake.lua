target("WornPreview", function()
    set_version("0.6.0")
    add_rules("ironman.plugin")
    add_rules("commonlibf4.plugin", {
        name = "WornPreview",
        author = "AlexDickerson",
        description = "Test: shows armor on a copy of the player's body in the container preview"
    })
    -- never copy into a game or mod folder as a side effect of building
    set_values("commonlib.plugin.install", false)
    add_files("src/*.cpp")
    add_syslinks("user32")
    set_pcxxheader("src/pch.h")
end)
