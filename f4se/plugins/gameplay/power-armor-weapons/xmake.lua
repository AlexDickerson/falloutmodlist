-- The list of small guns has no game dependency, so it is tested without the game.
target("PowerArmorWeaponsTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/*.cpp")
    add_includedirs("src", "../../../shared")
    -- Resolve shipped lists from the absolute test source path regardless of the test runner's working directory.
    add_cxxflags("/FC", {force = true})
    add_tests("default")
end)

target("ArmorRulesTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/rules/ArmorRulesTests.cpp")
    add_includedirs("src", "../../../shared")
    add_tests("default")
end)
