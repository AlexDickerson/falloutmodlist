target("Prone", function()
    set_version("0.1.5")
    add_rules("ironman.plugin")
    add_rules("commonlibf4.plugin", {
        name = "Prone",
        author = "AlexDickerson",
        description = "First person prone stance"
    })
    -- never copy into a game or mod folder as a side effect of building
    set_values("commonlib.plugin.install", false)
    add_files("src/*.cpp")
    set_pcxxheader("src/pch.h")
end)

-- The stance has no game dependency, so it is tested without the game.
target("ProneTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/*.cpp")
    add_includedirs("src")
    add_tests("default")
end)
