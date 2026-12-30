target("AmmoModifiers", function()
    set_version("0.2.0")
    add_rules("ironman.plugin")
    add_rules("commonlibf4.plugin", {
        name = "AmmoModifiers",
        author = "AlexDickerson",
        description = "Lets ammo types change how much armor counts, through Damage Threshold"
    })
    -- never copy into a game or mod folder as a side effect of building
    set_values("commonlib.plugin.install", false)
    add_files("src/*.cpp")
    add_includedirs("../damage-threshold/include")
    set_pcxxheader("src/pch.h")
end)

target("ArmorPierceTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/rules/ArmorPierceTests.cpp")
    add_includedirs("src", "../../shared")
    add_tests("default")
end)
