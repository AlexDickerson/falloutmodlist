# LiveRadio

Development only. One loaded placed radio in the player's cell. Reference=0 leaves it inactive. See the [Windows probe](../../../tools/live-radio-probe) for capture results and use restrictions.

## Test plan

1. In an isolated 1.10.163 / F4SE 0.6.23 test copy, find a switchable radio in an interior. Click it in the console and note its eight-digit placed REFR ID. Use a receiver with a quiet vanilla station or no broadcast so the original audio is distinguishable. Exit.
2. Enable only the LiveRadio artifact folder and its usual F4SE prerequisites in the test profile. Set Reference to that hex ID in F4SE/Plugins/LiveRadio.ini and leave Source=tone. Launch through F4SE. Confirm silence when off and a quiet 397 Hz tone when on. Turn either side toward it, turn around, approach and retreat beyond 1800 units. Check centering within 70, stereo reversal, fade and silence. Cross cells, pause, load, resume and toggle the receiver. Check master and world radio sliders independently including zero. Pip-Boy tuning must never produce the tone.
3. Exit. For a synthetic capture test run probe.exe serve, set Source=capture, Executable=probe.exe and copy the printed decimal PID and exact Session into that test INI. Launch within the two-minute window. Repeat step 2 with the 801 Hz signal and confirm the player reports pause on leaving range, switching off and pausing, then play on return. Check for a second direct sound path. Repeat with a missing PID and with no endpoint in a disposable environment. Expect silence and one warning. Restore tone and Reference=0 afterwards.

## Playback choice

A voice on the game's [XAudio2 graph](https://learn.microsoft.com/en-us/windows/win32/xaudio2/xaudio2-audio-graph) with [X3DAudio](https://learn.microsoft.com/en-us/windows/desktop/xaudio2/x3daudio-overview) would support speaker matrices but needs safe ownership across graph shutdown and device changes. CommonLib's BSSoundHandle exposes descriptor/file playback without an established live PCM queue. Neither lifetime contract was established for this build.

Instead the DLL renders directly in the game process through a separate shared [WASAPI render stream](https://learn.microsoft.com/en-us/windows/win32/api/audioclient/nf-audioclient-iaudioclient-getcurrentpadding) on the default multimedia output. It applies the game's master and world radio gains and equal-power stereo pan relative to player yaw. This approximates first person. No camera tracking, engine occlusion, reverb, surround, adjacent cells or suppression of the original station. The game's device may differ. There is no feedback path intended. Never select the game or an ancestor as source.

A worker schedules at most one outstanding task about every 33 ms. The task publishes two gains atomically. Stale snapshots expire after 250 ms. No audio, file, media calls or waits on game threads. Normal engine lookups can take internal locks. The worker primes 50 ms of mono PCM, adapts its interpolated read rate by up to 1% and caps history at 120 ms. Large scheduling gaps can still cause drops or re-priming. The output requests 40 ms. Capture starts on first activation and requests pause on deactivation. Use a dedicated controllable session. Activation can resume paused playback. PID and media identity are separately configured and must refer to the same authorized player. Process exit or device failure requires restart and updated settings.

## Evidence

All game integration is **UNVERIFIED** on 1.10.163 unless noted. No hooks, patches, station changes or Pip-Boy writes. RVAs are hex. IDs are from the pinned CommonLibF4 and the 1.10.163 address library.

* Released ammo-switch uses F4SE load messages, UI ID 548587 (58D0898, menu mode +1E0 also checked at E40C2) and player ID 412034 (59D6FD0). F4SE tasks run on a worker. Only the short task reads game objects.
* Form lookup ID 796114 (152C90) locks 58D4130 and searches 58D36C8 by numeric ID. [F4SE forms](https://github.com/ianpatt/f4se/blob/ea143b5/f4se/GameForms.h) gives flags +10 bits 5/11 and type +1A. [References](https://github.com/ianpatt/f4se/blob/ea143b5/f4se/GameReferences.h) and CommonLib agree on cell +B8, rotation +C0 (yaw +C8), position +D0, base +E0, loaded pointer +F0 and extras +100. FE4292 compares the player and adds position components. Yaw convention needs a turn test.
* 47D990 calls 47D3B0 and returns the receiver active byte on success. The latter reads extra C0 or falls back to the radio activator at +E0 (type 1B, flag +140 bit 4). At 47D819 the switch compares extra +28, calls CC3120 with the new bool and stores it at 47D84B.
* BSAudioManager ID 1321158 (5B0D208) returned by 1AC9A70. At 1AEEB92 the game multiplies +210 master, voice level and category virtual slot 2. 2A6D80B constructs WorldRadioCategory_DO at 5A58B60 with type 86 (SNCT). 2D1B70 initializes form +20. 4BCFE5 installs the category interface vtable at +30 (ID 617399, 2C92068). Slot 2 at 4BD570 multiplies parent, snapshot and slider factors.
