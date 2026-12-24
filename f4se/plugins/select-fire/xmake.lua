target("SelectFire", function()
    set_version("0.2.0")
    add_rules("ironman.plugin")
    add_rules("commonlibf4.plugin", {
        name = "SelectFire",
        author = "AlexDickerson",
        description = "Switches the gun in hand between semi-auto and full auto with one key"
    })
    -- never copy into a game or mod folder as a side effect of building
    set_values("commonlib.plugin.install", false)
    add_files("src/*.cpp")
    set_pcxxheader("src/pch.h")
end)
