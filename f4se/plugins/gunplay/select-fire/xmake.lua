-- The fire selector has no game dependency, so it is tested without the game.
target("SelectFireTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/*.cpp")
    add_includedirs("src", "../../../shared")
    add_tests("default")
end)
