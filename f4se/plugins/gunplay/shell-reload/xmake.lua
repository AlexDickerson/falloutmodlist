-- The count and the jumps have no game dependency, so they are tested without the game.
target("ShellReloadTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/*.cpp")
    add_includedirs("src")
    add_tests("default")
end)
