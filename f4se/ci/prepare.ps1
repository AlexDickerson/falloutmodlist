# Run from f4se on the planner, workers and library cache job.
$ErrorActionPreference = 'Stop'
$vs = & "${env:ProgramFiles(x86)}/Microsoft Visual Studio/Installer/vswhere.exe" -latest -products * -property installationPath
$msvc = (Get-Content "$vs/VC/Auxiliary/Build/Microsoft.VCToolsVersion.default.txt").Trim()
$sdk = (Get-ChildItem "${env:ProgramFiles(x86)}/Windows Kits/10/Include" -Directory | Sort-Object Name | Select-Object -Last 1).Name
$lib = git rev-parse HEAD:f4se/lib/commonlibf4
if (!$msvc -or !$sdk -or $LASTEXITCODE -or !$lib) { throw 'Cannot identify the library or toolchain' }
$toolchain = "$msvc-$sdk"
if ($env:EXPECTED_TOOLCHAIN -and $env:EXPECTED_TOOLCHAIN -ne $toolchain) {
    throw "Runner toolchain $toolchain differs from the plan ($env:EXPECTED_TOOLCHAIN)"
}
"TOOLCHAIN=$toolchain" >> $env:GITHUB_ENV
"toolchain=$toolchain" >> $env:GITHUB_OUTPUT
"library=$lib" >> $env:GITHUB_OUTPUT
"packages=$env:LOCALAPPDATA/.xmake" >> $env:GITHUB_OUTPUT
$commit = $env:GITHUB_SHA.Substring(0, 7)
if ($env:GITHUB_EVENT_NAME -eq 'pull_request') {
    $pull = (Get-Content -Raw $env:GITHUB_EVENT_PATH | ConvertFrom-Json).pull_request
    $commit = $pull.head.sha.Substring(0, 7) + ", pull request $($pull.number)"
}
"BUILD_COMMIT=$commit" >> $env:GITHUB_ENV
