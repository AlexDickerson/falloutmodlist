target("MuzzleFlash", function()
    set_version("0.1.3")
    add_rules("ironman.plugin")
    add_rules("commonlibf4.plugin", {
        name = "MuzzleFlash",
        author = "AlexDickerson",
        description = "The muzzle flash depends on the muzzle device and the barrel length"
    })
    -- never copy into a game or mod folder as a side effect of building
    set_values("commonlib.plugin.install", false)
    add_files("src/*.cpp")
    set_pcxxheader("src/pch.h")
end)

-- The table and the choice of look have no game dependency, so they are tested without the game.
target("MuzzleFlashTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/*.cpp")
    add_includedirs("src", "../../shared")
    add_tests("default")
end)

target("FlashGeometryTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/rules/FlashGeometryTests.cpp")
    add_includedirs("src", "../../shared")
    add_tests("default")
end)
