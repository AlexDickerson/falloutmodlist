target("SelectFire", function()
    set_version("0.11.0")
    add_rules("ironman.plugin")
    add_rules("commonlibf4.plugin", {
        name = "SelectFire",
        author = "AlexDickerson",
        description = "Switches the gun in hand between semi-auto, burst and full auto with one key"
    })
    -- never copy into a game or mod folder as a side effect of building
    set_values("commonlib.plugin.install", false)
    add_files("src/*.cpp")
    add_includedirs("include")
    set_pcxxheader("src/pch.h")
end)

-- The fire selector has no game dependency, so it is tested without the game.
target("SelectFireTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/*.cpp")
    add_includedirs("src", "../../shared")
    add_tests("default")
end)
