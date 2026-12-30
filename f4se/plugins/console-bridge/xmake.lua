add_requires("minhook v1.3.4")

target("ConsoleBridge", function()
    set_version("0.6.10")
    add_rules("ironman.plugin")
    add_rules("commonlibf4.plugin", {
        name = "ConsoleBridge",
        author = "AlexDickerson",
        description = "Development tool: runs console commands from files and returns their output"
    })
    -- never copy into a game or mod folder as a side effect of building
    set_values("commonlib.plugin.install", false)
    add_packages("minhook")
    add_syslinks("ole32", "windowscodecs")
    add_files("src/*.cpp")
    set_pcxxheader("src/pch.h")
end)

-- The mailbox has no game dependency, so it is tested without the game.
target("ConsoleBridgeTests", function()
    set_kind("binary")
    set_default(false)
    add_files("src/Mailbox.cpp", "tests/*.cpp")
    add_includedirs("src")
    add_syslinks("d3dcompiler")
    add_tests("default")
end)
