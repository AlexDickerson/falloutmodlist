# Dialogue Deck

Development fixture for Fallout 4 1.10.163 and F4SE 0.6.23. Excluded from release. The shipped INI is off. No ESP, patches, dialogue hooks or new game layouts. The native result is an in-memory destination number logged once in DialogueDeck.log. There is no quest, scene or save integration. The optional driver check below changes only a disposable character.

## Test with the panel

In a test copy with PrismaUI F4, set bEnabled=1 and bDriver=0 in F4SE/Plugins/DialogueDeck.ini under [Test] before launch. In unpaused gameplay outside a dialogue, F7 opens seven choices and F8 opens fourteen. These keys are observed, so check for competing bindings first.

- Read across each numbered pair. Left/right step through the list, up/down follow a column, Home/End jump. Option 5 is unavailable. Hover and click or press Enter. The panel should disappear. Expect 107 for choice 7 and 114 for 14.
- Wheel or Page Up/Down reads overflowing choices. W/S scrolls the speaker. Space moves from speaker line 1 to 2. Escape or Leave cancels. F4, F7 or F8 also cancels an active test when the game receives the key.
- Repeat with the page missing, the provider absent and bEnabled=0 separately. Check that ordinary conversation, walking and menus still work. There is no stock menu suppression. A missing render acknowledgment never acquires focus. A pending test can be cancelled with the same key.
- Verify real keyboard and mouse delivery, Escape handling, focus restoration after load, and long localized text on the target PC. These integrations are UNVERIFIED. The implementation follows Field Inventory's KeyHandler, view lifecycle and game-thread binding. It references its existing PrismaUI API header. The CSS adapts that project's panel.css. Local condensed type falls back to monospace.

## Without the panel

For an isolated server test only, set bEnabled=1 and bDriver=1. This bypasses the view, using the same native conversation and reply checks. Send individual keyboard presses through Console Bridge, leaving a short gap between them. 118 and 119 start the nodes, 112 attempts disabled 5, 113 picks the last reply, 114 skips and 115 leaves. Inspect the node JSON and results in DialogueDeck.log. Restart with all flags zero for the disabled control. A driver pass cannot verify a visible menu.

For a console-visible result only in a numbered disposable test copy, also set bCountCaps=1. Read the baseline with `player.getitemcount f`. Each accepted reply adds its ID in caps through the game console API. Check that blocked 5 and leaving do nothing. Pick the last reply, read the count, undo with `player.removeitem f 7` or `player.removeitem f 14` as appropriate and confirm the baseline before repeating. Do not save. The panel, normal game and default driver do not run this check.

## Authoring boundary

The ordered fixture in src/Conversation.h supplies stable IDs, availability and destinations. The page echoes a generation and ID. Only the native side resolves results. Writers would supply localized prompts, conditions and explicit destinations. Implementers would connect those destinations to scenes or stages and recheck eligibility against the live actor. Existing game dialogue is never imported. Speech checks would need the game's roll, outcome and animation completion. Trade would need a native barter handoff, release of focus and a fresh context on return. Neither is implemented here.
