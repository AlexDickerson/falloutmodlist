target("ErrorReport", function()
    set_version("0.1.0")
    add_rules("ironman.plugin")
    add_rules("commonlibf4.plugin", {
        name = "ErrorReport",
        author = "AlexDickerson",
        description = "A key that collects a note, screenshot and logs into one report"
    })
    -- never copy into a game or mod folder as a side effect of building
    set_values("commonlib.plugin.install", false)
    add_files("src/*.cpp")
    add_syslinks("ole32", "windowscodecs", "advapi32")
    set_pcxxheader("src/pch.h")
end)

-- Cleaning and formatting have no game dependency, so they are tested without the game.
target("ErrorReportTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/*.cpp")
    add_includedirs("src")
    add_tests("default")
end)
