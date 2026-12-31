target("ShootableLights", function()
    set_version("0.1.0")
    add_rules("ironman.plugin")
    add_rules("commonlibf4.plugin", {
        name = "ShootableLights",
        author = "AlexDickerson",
        description = "Player bullets extinguish nearby ceiling lamp light sources"
    })
    set_values("commonlib.plugin.install", false)
    add_files("src/*.cpp")
    set_pcxxheader("src/pch.h")
end)
