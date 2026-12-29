# Live radio probe

Build from this directory in an x64 MSVC Developer Prompt with a current Windows SDK.

```
cl /EHsc /std:c++20 /DNOMINMAX /O2 main.cpp ole32.lib mmdevapi.lib windowsapp.lib shell32.lib user32.lib /Fe:probe.exe
probe.exe
probe.exe selftest
```

The first run plays quiet generated test tones with a new nonpersistent session, changes only that session's mixer values and captures only its own process tree. No audio files. Peak and rising zero crossings use samples after 200 ms. First signal is the first threshold crossing including any queued tail, meaningful only from silence. The second run registers a private media session and checks its own playback transitions.

For the [plugin test](../../f4se/plugins/live-radio) use `probe.exe serve` for two minutes. Manual commands `probe.exe state ID`, `probe.exe pause ID` and `probe.exe play ID` require an exact authorized Windows session ID (4 playing, 5 paused). Only for a later authorized navigation check, `probe.exe open spotify:playlist:ID` accepts a 22-character alphanumeric playlist ID and asks the registered handler to open it. Shell success only confirms dispatch. Check the app's displayed queue separately before and after Play. Do not run capture during this check.

**Stage 1, verified with synthetic tones on Windows build 26300.** Process loopback heard the 801 Hz parent and 983 Hz child. First signal arrived about 47 ms after starting to feed samples (tick counter, includes render scheduling, no acoustic or in-game latency measurement). [Session mixer](https://learn.microsoft.com/en-us/windows/win32/api/audioclient/nn-audioclient-isimpleaudiovolume) mute and volume zero both reduced peak from 64 to 1 PCM count after settling. Neither preserved the tone. Pause, resume and a frequency change to 1207 Hz worked. A replacement child needed fresh capture on its new PID. [Microsoft](https://learn.microsoft.com/en-us/windows/win32/api/audioclientactivationparams/ne-audioclientactivationparams-audioclient_activation_type) specifies build 20348, so do not promise support on 19041.

**Routing hypothesis, untested.** Use [per-app output](https://support.microsoft.com/en-us/windows/hardware/audio/fix-app-audio-not-working-while-system-sounds-work-in-windows) to an existing connected, unused output with no audible speakers. Keep its session unmuted. Disconnecting it could restore double playback. A virtual sink could provide a stable silent destination if there is no spare endpoint, at the cost of a driver and routing setup. Neither was tried.

**Stage 2, verified on the probe only.** Windows media controls returned Playing, Paused and Playing. Match one exact SourceAppUserModelId and reject zero or multiple matches. [Windows Play](https://learn.microsoft.com/en-us/uwp/api/windows.media.control.globalsystemmediatransportcontrolssession) takes no playlist ID. **Guess** from [Spotify links](https://developer.spotify.com/business/documentation/web-api/concepts/spotify-uris-ids) and a [2022 staff reply](https://community.spotify.com/forum/en/discussion/5394459/spotify-links-dont-automatically-start-playing-the-song-playlist-anymore) about other platforms is that opening a playlist displays it and Play may resume the previous queue. Desktop behavior is untested. No Spotify launch or Web API calls.

**Listener terms, interpretation only.** The [Australian terms](https://www.spotify.com/au/legal/end-user-agreement/) grant “personal, non-commercial use of the Spotify Service and the Content”. The [guidelines](https://www.spotify.com/au/legal/user-guidelines/) prohibit “copying, reproducing, redistributing, "ripping," recording, transferring, performing” and “any other use which is not expressly permitted under the Agreements or applicable law”. Live buffering and replay could count as reproduction or transfer even without a saved recording. No clear permission found. Keep Spotify out of a public release pending permission or legal review.
