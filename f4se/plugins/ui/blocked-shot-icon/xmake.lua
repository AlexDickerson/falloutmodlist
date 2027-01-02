-- Which icon a hit gets has no game dependency, so it is tested without the game.
target("BlockedShotIconTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/*.cpp")
    add_includedirs("src")
    add_tests("default")
end)
