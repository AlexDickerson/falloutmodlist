target("ObjectSwapper", function()
    set_version("0.1.0")
    add_rules("ironman.plugin")
    add_rules("commonlibf4.plugin", {
        name = "ObjectSwapper",
        author = "powerofthree, AlexDickerson",
        description = "Swaps placed objects for others, as _SWAP.ini files say. From Base Object Swapper by powerofthree"
    })
    -- never copy into a game or mod folder as a side effect of building
    set_values("commonlib.plugin.install", false)
    add_files("src/*.cpp")
    set_pcxxheader("src/pch.h")
end)

-- Reading the files has no game dependency, so it is tested without the game.
target("ObjectSwapperTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/*.cpp")
    add_includedirs("src")
    add_tests("default")
end)
