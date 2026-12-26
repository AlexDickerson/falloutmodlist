target("MenuProof", function()
    set_version("0.1.0")
    add_rules("ironman.plugin")
    add_rules("commonlibf4.plugin", {
        name = "MenuProof",
        author = "AlexDickerson",
        description = "Test: runs the container and vendor menus hidden behind a PrismaUI page"
    })
    -- never copy into a game or mod folder as a side effect of building
    set_values("commonlib.plugin.install", false)
    add_files("src/*.cpp")
    set_pcxxheader("src/pch.h")
end)
