-- The color math and the list have no game dependency, so they are tested without the game.
target("WorldColorsTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/*.cpp")
    add_includedirs("src")
    add_tests("default")
end)
