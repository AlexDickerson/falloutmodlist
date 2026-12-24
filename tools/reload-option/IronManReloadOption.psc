Scriptname IronManReloadOption extends Quest Const
{Keeps the Tactical Reload option of See-Through Scopes switched on.
There is no compiler in this toolchain: build.py holds the same code as
instructions and writes the .pex. Change both together.

The scope mod's gun behavior ignores mid-magazine reloads while the option is off,
which is its default. The option lives in two places. The scope script copies the
global into its own variable once, after leaving the Vault, so an older save needs
the function call and a new game needs the global.}

Event OnQuestInit()
	RegisterForRemoteEvent(Game.GetPlayer(), "OnPlayerLoadGame")
	Apply()
	StartTimer(15.0, 0)	; the scope script may not have found the player yet
EndEvent

Event Actor.OnPlayerLoadGame(Actor akSender)
	Apply()
	StartTimer(15.0, 0)
EndEvent

Event OnTimer(int aiTimerID)
	Apply()
EndEvent

Function Apply()
	GlobalVariable option = Game.GetFormFromFile(0x000EE1BE, "3dscopes.esp") as GlobalVariable
	If option
		option.SetValue(1.0)
	EndIf
	SeeThroughScopesController scopes = Game.GetFormFromFile(0x0009029D, "3dscopes.esp") as SeeThroughScopesController
	If scopes
		scopes.setPatchTacticalReload(True)
	EndIf
EndFunction
