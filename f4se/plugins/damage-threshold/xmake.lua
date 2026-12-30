add_requires("minhook v1.3.4")

target("DamageThreshold", function()
    set_version("0.3.0")
    add_rules("ironman.plugin")
    add_rules("commonlibf4.plugin", {
        name = "DamageThreshold",
        author = "AlexDickerson",
        description = "Armor subtracts from the damage of a hit, on the body part that was hit"
    })
    -- never copy into a game or mod folder as a side effect of building
    set_values("commonlib.plugin.install", false)
    add_packages("minhook")
    add_files("src/*.cpp")
    add_includedirs("include")
    set_pcxxheader("src/pch.h")
end)

-- The rule and the settings have no game dependency, so they are tested without the game.
target("DamageThresholdTests", function()
    set_kind("binary")
    set_default(false)
    add_files("src/Rule.cpp", "src/Settings.cpp", "tests/*.cpp")
    add_includedirs("src")
    add_tests("default")
end)

target("HitAmountsTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/rules/HitAmountsTests.cpp")
    add_includedirs("src", "../../shared")
    add_tests("default")
end)
