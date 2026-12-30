target("Interactions", function()
    set_version("0.1.0")
    add_rules("ironman.plugin")
    add_rules("commonlibf4.plugin", {
        name = "Interactions",
        author = "AlexDickerson",
        description = "Prompts to equip, eat, take, trade and fill bottles, and glass that breaks when it is shot"
    })
    -- never copy into a game or mod folder as a side effect of building
    set_values("commonlib.plugin.install", false)
    add_files("src/*.cpp")
    add_includedirs("../gun-noise/include")
    set_pcxxheader("src/pch.h")
end)

-- The rules have no game dependency, so they are tested without the game.
target("InteractionsTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/*.cpp")
    add_includedirs("src")
    add_tests("default")
end)
