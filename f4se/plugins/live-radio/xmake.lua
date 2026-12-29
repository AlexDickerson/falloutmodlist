target("LiveRadio", function()
    set_version("0.1.0")
    add_rules("ironman.plugin")
    add_rules("commonlibf4.plugin", {
        name = "LiveRadio",
        author = "AlexDickerson",
        description = "Prototype live sound at one placed receiver"
    })
    set_values("commonlib.plugin.install", false)
    add_syslinks("ole32", "mmdevapi", "windowsapp")
    add_files("src/*.cpp")
    set_pcxxheader("src/pch.h")
end)

target("LiveRadioTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/*.cpp")
    add_includedirs("src")
    add_tests("default")
end)
