target("DialogueDeck", function()
    set_version("0.1.0")
    add_rules("ironman.plugin")
    add_rules("commonlibf4.plugin", {
        name = "DialogueDeck",
        author = "AlexDickerson",
        description = "Opt-in dialogue panel test"
    })
    set_values("commonlib.plugin.install", false)
    add_files("src/*.cpp")
    add_includedirs("../field-inventory/src")
    set_pcxxheader("src/pch.h")
end)

target("DialogueDeckTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/*.cpp")
    add_includedirs("src")
    add_tests("default")
end)
