target("BulletSpeed", function()
    set_version("0.3.0")
    add_rules("ironman.plugin")
    add_rules("commonlibf4.plugin", {
        name = "BulletSpeed",
        author = "AlexDickerson",
        description = "A bullet flies at the speed of the loaded round, whatever projectile an attachment gives it, and sounds like it going past"
    })
    -- never copy into a game or mod folder as a side effect of building
    set_values("commonlib.plugin.install", false)
    add_files("src/*.cpp")
    set_pcxxheader("src/pch.h")
end)

-- The choice of speed has no game dependency, so it is tested without the game.
target("BulletSpeedTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/*.cpp")
    add_includedirs("src")
    add_tests("default")
end)

target("AimCorrectionTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/rules/AimCorrectionTests.cpp")
    add_includedirs("src", "../../shared")
    add_tests("default")
end)
