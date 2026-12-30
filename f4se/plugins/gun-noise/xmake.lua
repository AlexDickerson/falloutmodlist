target("GunNoise", function()
    set_version("0.2.0")
    add_rules("ironman.plugin")
    add_rules("commonlibf4.plugin", {
        name = "GunNoise",
        author = "AlexDickerson",
        description = "How far enemies hear a shot depends on the suppressor and the loaded round"
    })
    -- never copy into a game or mod folder as a side effect of building
    set_values("commonlib.plugin.install", false)
    add_files("src/*.cpp")
    add_includedirs("include")
    set_pcxxheader("src/pch.h")
end)

-- The choice of noise has no game dependency, so it is tested without the game.
target("GunNoiseTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/*.cpp")
    add_includedirs("src")
    add_tests("default")
end)

target("NoiseReadingTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/rules/NoiseReadingTests.cpp")
    add_includedirs("src", "../../shared")
    add_tests("default")
end)
