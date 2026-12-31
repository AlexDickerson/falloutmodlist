add_requires("nlohmann_json v3.11.3")

target("SiteMarkers", function()
    set_version("0.1.4")
    add_rules("ironman.plugin")
    add_rules("commonlibf4.plugin", {
        name = "SiteMarkers",
        author = "AlexDickerson",
        description = "Development tool: marks places and objects in the game, with notes, and writes them to a file"
    })
    -- never copy into a game or mod folder as a side effect of building
    set_values("commonlib.plugin.install", false)
    add_packages("nlohmann_json")
    add_files("src/*.cpp")
    set_pcxxheader("src/pch.h")
end)

-- The marker list and the geometry have no game dependency, so they are tested without the game.
target("SiteMarkersTests", function()
    set_kind("binary")
    set_default(false)
    add_packages("nlohmann_json")
    add_files("tests/*.cpp")
    add_includedirs("src")
    add_tests("default")
end)
