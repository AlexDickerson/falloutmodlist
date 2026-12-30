-- Shared build for every F4SE plugin in this repo. Each folder in plugins/ is one plugin.
set_xmakever("3.0.0")
set_project("falloutmodlist")
set_arch("x64")
set_languages("c++23")
set_warnings("allextra")
set_encodings("utf-8")
set_license("GPL-3.0")

add_rules("mode.debug", "mode.releasedbg")
set_defaultmode("releasedbg")

-- For every plugin: gives it shared/ and BuildCommit.h, which names the commit that is being built.
rule("ironman.plugin", function()
    on_config(function(target)
        -- GitHub builds a pull request from a merge commit that is in no branch, so the workflow passes the real one.
        local commit = os.getenv("BUILD_COMMIT")
        if not commit or commit == "" then
            commit = try { function() return os.iorunv("git", { "describe", "--always", "--dirty", "--exclude=*" }, { curdir = os.projectdir() }) end }
        end
        commit = (commit or "unknown"):trim()

        local folder = path.join(target:autogendir(), "commit")
        local file = path.join(folder, "BuildCommit.h")
        local text = format('#pragma once\n\ninline constexpr const char* BUILD_COMMIT{ "%s" };\n', commit)
        if not os.isfile(file) or io.readfile(file) ~= text then
            io.writefile(file, text)
        end
        target:add("includedirs", folder, path.join(os.projectdir(), "shared"))
    end)
end)

includes("lib/commonlibf4")
-- Shared tests run once when CI splits a full build across runners.
if os.getenv("SKIP_SHARED_TESTS") ~= "true" then
    includes("shared")
end

-- BUILD_PLUGINS="gun-noise,magazines" builds only those folders. Without it, every plugin is built.
local only = os.getenv("BUILD_PLUGINS")
if only == "@shared" then
    -- A changed shared test can run without rebuilding any DLL.
elseif only and only ~= "" then
    for _, name in ipairs(only:split(",")) do
        includes(path.join("plugins", name, "xmake.lua"))
    end
else
    includes("plugins/*/xmake.lua")
end
