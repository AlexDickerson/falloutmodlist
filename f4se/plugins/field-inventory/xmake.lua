target("FieldInventory", function()
    set_version("0.22.6")
    add_rules("ironman.plugin")
    add_rules("commonlibf4.plugin", {
        name = "FieldInventory",
        author = "AlexDickerson",
        description = "Test panel for a new inventory screen, drawn by PrismaUI"
    })
    -- never copy into a game or mod folder as a side effect of building
    set_values("commonlib.plugin.install", false)
    add_files("src/*.cpp")
    add_includedirs("include", "../item-card-info/include", "../rig/include", "../hud/include", "../select-fire/include", "../gun-lights/include", "../night-vision-light/include", "../magazines/include")
    add_syslinks("ole32", "windowscodecs")  -- the map picture as a JPEG
    set_pcxxheader("src/pch.h")
end)

-- Writing the item data has no game dependency, so it is tested without the game.
target("FieldInventoryTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/*.cpp")
    add_includedirs("src")
    add_tests("default")
end)
