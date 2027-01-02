-- Choosing the next ammo has no game dependency, so it is tested without the game.
target("AmmoSwitchTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/*.cpp")
    add_includedirs("src")
    add_tests("default")
end)
