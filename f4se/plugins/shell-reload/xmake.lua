target("ShellReload", function()
    set_version("0.2.0")
    add_rules("ironman.plugin")
    add_rules("commonlibf4.plugin", {
        name = "ShellReload",
        author = "AlexDickerson",
        description = "Guns that load single rounds load only as many as are missing. Based on HaBCR by MasterShrew (EnclaveShrew)"
    })
    -- never copy into a game or mod folder as a side effect of building
    set_values("commonlib.plugin.install", false)
    add_files("src/*.cpp")
    add_includedirs("../magazines/include")
    set_pcxxheader("src/pch.h")
end)

-- The count and the jumps have no game dependency, so they are tested without the game.
target("ShellReloadTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/*.cpp")
    add_includedirs("src")
    add_tests("default")
end)
