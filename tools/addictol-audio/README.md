# Addictol audio recovery check

These changes modify [Dear-Modding-FO4/Addictol Audio Switch](https://github.com/Dear-Modding-FO4/Addictol/blob/d5d4e26fbd1f37d9b98f0b562ec4fb13f97a6fae/Addictol/Source/Modules/AdModuleAudioSwitch.cpp) as of 2027-01-01. GPLv3 with the upstream [exceptions](https://github.com/Dear-Modding-FO4/Addictol/blob/d5d4e26fbd1f37d9b98f0b562ec4fb13f97a6fae/EXCEPTIONS). See [license](../../f4se/LICENSE) and [exception text](../../f4se/EXCEPTIONS). Preserve notices and provide corresponding source including the used modding library sources for any future binary distribution. This check publishes no DLL.

Keep one graph owner with Audio Switch enabled. Windows notifications and critical errors request work on the audio thread. After 200 ms of quiet the thread builds a candidate, marks active and newly arriving sounds for retirement and waits for prepared voices to leave. Calling Stop on the invalidated XAudio engine can crash. A new notification during draining cancels the candidate. Missing endpoints and drain timeouts retry with bounded backoff. Repeated failures stay quiet after the first waiting line. A successful switch reports graph restart and counts newly marked sounds. No device identifiers are recorded.

## Reproduce

From the project root in a disposable x64 VS 2022 developer shell with v143, Windows SDK, Python 3.11+, Git and NASM 3.02 on PATH, run each command only if the previous one succeeded.

```powershell
git clone --no-checkout https://github.com/Dear-Modding-FO4/Addictol.git source
git -C source checkout --detach d5d4e26fbd1f37d9b98f0b562ec4fb13f97a6fae
git -C source submodule update --init --recursive
python tools/addictol-audio/apply.py source
python tools/addictol-audio/test_audio.py source
Set-Location source
msbuild VC/Addictol.sln /m /p:Configuration=Release /p:Platform=x64
Get-FileHash .Build/F4SE/Plugins/Addictol.dll
```

The source blob check rejects drift or a second application. Each `@@ start end` in changes.txt replaces the indicated one-based lines up to but excluding end. The new header lives beside the module. The mock compiles selected patched functions with fake graph, time, sound and endpoint objects.

**Runtime behavior remains unverified.** Confirm the unmodified idle path first. Switch outputs at the menu, while loading and during rapid near and distant fire. Remove the last endpoint and restore it, including the same device. Check for resumed dialogue, radio, music and fresh shots, no duplicate replay, and clean exit during a switch. A persistent prepared voice, repeated timeout, silent output or crash fails the test. No new game addresses, hooks or layouts.
