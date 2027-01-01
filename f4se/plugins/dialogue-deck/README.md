# Dialogue Deck

Development fixture for Fallout 4 1.10.163 and F4SE 0.6.23. Excluded from release. The shipped INI is off. No ESP, dialogue hooks or new game layouts. The enabled test observes menu input. The native result is an in-memory destination number logged once in DialogueDeck.log. There is no quest, scene or save integration. The optional driver check below changes only a disposable character.

## Test with the panel

In a test copy with PrismaUI F4, set bEnabled=1 and bDriver=0 in F4SE/Plugins/DialogueDeck.ini under [Test] before launch. In unpaused gameplay outside a dialogue, the left and right bracket keys open seven and fourteen choices respectively (US layout). Set iSevenKey and iFourteenKey under [Test] to distinct Windows virtual-key numbers. Zero disables a binding. Duplicates, Escape, F1 through F4 and F7/F8 are ignored. The open keys pass through to the game, so choose unused keys.

- Read across each numbered pair. Left/right step through the list, up/down follow a column, Home returns to the first choice. Use Right to advance through the list. End belongs to another menu. Option 5 is unavailable. Hover and click or press Enter. The panel should disappear. Expect 107 for choice 7 and 114 for 14.
- Wheel or Page Up/Down reads overflowing choices. W/S scrolls the speaker. Space moves from speaker line 1 to 2. Escape or Leave cancels. F4 or either launch key also cancels an active test when the game receives the key.
- Repeat with the page missing, the provider absent and bEnabled=0 separately. Check that ordinary conversation, walking and menus still work. There is no stock menu suppression. A missing render acknowledgment never acquires focus. A pending test can be cancelled with the same key.
- Verify real keyboard and mouse delivery, Escape handling, focus restoration after load, and long localized text on the target PC. These integrations are UNVERIFIED. The implementation follows Field Inventory's KeyHandler, view lifecycle and game-thread binding. It references its existing PrismaUI API header. The CSS adapts that project's panel.css. Local condensed type falls back to monospace.

## Keyboard checks

Escape and Space use virtual keys 27 and 32 even without a DOM key name. With a reply focused, Space should advance one line without accepting a choice. Test taps and holds. While Deck owns input, PlayerControls slot 0 (UNVERIFIED on PC, as used in Site Markers) sees neutral directional values and no jump presses. Other receivers get the original events. No persistent movement flags are changed. Test W held before opening and pressed while open, then movement after each exit and failed load.

## Optional PC dialogue focus diagnostic

In a disposable profile set bEnabled=1, bDriver=0, bDialogueProbe=1 and iFocusMode=3 under [Test] before loading a save. Only openings over an existing DialogueMenu use this setting. Mode 3 cycles normal, disableFocusMenu and FocusOverlay on successive attempts. To repeat one mode set 0, 1 or 2 respectively before launch. Unsupported overlay capability fails closed without substituting another mode.

Visit Myrna at the Diamond City Market counter during trade hours after introductions. Activate her and wait for four replies. Press [ once, wait two seconds, then Escape. Wait another second and compare all four replies. Choose Barter once and check that trade opens once, exit, then speak again. Repeat for all three attempts in the same session. If the prompt drops, note when and restart the conversation. Avoid clicking or navigating during focus as the overlay may pass input through. The probe ignores fixture replies and skips. It closes on dialogue loss or after 15 seconds of focus. Set bDialogueProbe=0 and iFocusMode=0 and restart to restore normal guards. Set bEnabled=0 to disable Deck.

In DialogueDeck.log compare the mode, focus flag and menu stack before, at request, during acquired focus, on closure and after release. Check the Escape line, keyboard return, lack of pause and a single native response. No acquired focus or unavailable labels makes the corresponding check inconclusive. The read-only display walk is UNVERIFIED on DialogueMenu. It uses the same menuObj and GFx access as Field Inventory Bench, reading visible text by display path. Compare against the screen since decorative fields can also appear. Keep logs private. No response handlers are invoked.

## Interruption checks

While a trial is active, menu input checks for death, a competing menu or panel, real dialogue, and loss of keyboard focus without waiting for a button. HUD, cursor and provider layers are allowed. A new view gets up to one second to acquire focus. Once acquired, loss closes it on the next check. An unanswered render request expires after three seconds.

The MenuControls input hook (slot 0, UNVERIFIED on PC) follows Site Markers' MenuInput and IsNotesEscape. It stores the previous function before installing the hook. The press goes through, but Deck withholds the matching held and release events from the menu handler and restores the queue for other receivers. Menu names follow Console Bridge Probe and Field Inventory. No hook is installed when the plugin is off.

On PC, tap Escape and hold it across closure in separate trials. Release must leave gameplay running. The next fresh Escape must still pause. Also click Leave and check the next Escape. Take focus away, open another menu or conversation, and test death without pressing a second key. Verify the panel disappears, the other menu keeps input and stale clicks have no effect. Confirm F7 and F8 remain available to other tools.

## Without the panel

For an isolated server test only, set bEnabled=1 and bDriver=1. This bypasses the view, using the same native conversation and reply checks. Send individual keyboard presses through Console Bridge, leaving a short gap between them. 219 and 221 start the nodes, 112 attempts disabled 5, 113 picks the last reply, 114 skips and 115 leaves. Inspect the node JSON and results in DialogueDeck.log. Restart with all flags zero for the disabled control. A driver pass cannot verify a visible menu.

For a console-visible result only in a numbered disposable test copy, also set bCountCaps=1. Read the baseline with `player.getitemcount f`. Each accepted reply adds its ID in caps through the game console API. Check that blocked 5 and leaving do nothing. Pick the last reply, read the count, undo with `player.removeitem f 7` or `player.removeitem f 14` as appropriate and confirm the baseline before repeating. Do not save. The panel, normal game and default driver do not run this check.

## Authoring boundary

The ordered fixture in src/Conversation.h supplies stable IDs, availability and destinations. The page echoes a generation and ID. Only the native side resolves results. Writers would supply localized prompts, conditions and explicit destinations. Implementers would connect those destinations to scenes or stages and recheck eligibility against the live actor. Existing game dialogue is never imported. Speech checks would need the game's roll, outcome and animation completion. Trade would need a native barter handoff, release of focus and a fresh context on return. Neither is implemented here.
