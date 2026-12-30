target("WeaponStrength", function()
    set_version("0.5.1")
    add_rules("ironman.plugin")
    add_rules("commonlibf4.plugin", {
        name = "WeaponStrength",
        author = "AlexDickerson",
        description = "Guns need Strength to be handled well"
    })
    -- never copy into a game or mod folder as a side effect of building
    set_values("commonlib.plugin.install", false)
    add_files("src/*.cpp")
    set_pcxxheader("src/pch.h")
end)

-- The penalties and the sway have no game dependency, so they are tested without the game.
target("WeaponStrengthTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/*.cpp")
    add_includedirs("src")
    add_tests("default")
end)

target("GunHandlingTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/rules/GunHandlingTests.cpp")
    add_includedirs("src", "../../shared")
    add_tests("default")
end)
