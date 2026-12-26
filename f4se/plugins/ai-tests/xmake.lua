target("AITestRunner", function()
    set_version("0.5.2")
    add_rules("ironman.plugin")
    add_rules("commonlibf4.plugin", {
        name = "AITestRunner",
        author = "AlexDickerson",
        description = "Development tool: plays scripted enemy AI tests by itself and records them"
    })
    -- never copy into a game or mod folder as a side effect of building
    set_values("commonlib.plugin.install", false)
    add_files("src/*.cpp")
    set_pcxxheader("src/pch.h")
end)

-- Reading and stepping through a plan has no game dependency, so it is tested without the game.
target("AITestRunnerTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/*.cpp")
    add_includedirs("src")
    add_tests("default")
end)
