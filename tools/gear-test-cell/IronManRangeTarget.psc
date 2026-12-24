Scriptname IronManRangeTarget extends Actor Const
{Keeps a range target standing still, and brings it back after it dies.
There is no compiler in this toolchain: pex.py holds the same code as
instructions and writes the .pex. Change both together.

No single event is trusted. OnLoad may not run for a target that was added to a
room the save is already in. A target killed while its AI is off can get stuck
halfway: it counts as dead and can be looted, but stays upright. So several events
start the same timer, and the timer does the work.

AI must stay on until the body has loaded. Switched off earlier, targets showed up
with tiny hitboxes and black heads. Until then they are only restrained, and their
record makes them cowards, so they shouldn't fight. Restrained targets still walked
a few steps in that time, so their speed is zero too, and their record has a package
that keeps them where they were placed.

With Papyrus logging on, every step goes to Logs\Script\User\GearTest.0.log.}

Event OnInit()
	Log("init")
	StartTimer(3.0, 0)
EndEvent

Event OnLoad()
	Log("loaded")
	If !IsDead()
		Hush()
		EnableAI(True, False)	; a save may have stored it switched off
	EndIf
	StartTimer(2.0, 0)	; time to equip its gear and settle
EndEvent

Event OnUnload()
	Log("unloaded")
	EnableAI(True, False)	; so the next visit loads it properly
EndEvent

Event OnCombatStateChanged(Actor akTarget, int aeCombatState)
	If !IsDead()
		Log("combat state changed")
		Hush()
	EndIf
EndEvent

Event OnDying(Actor akKiller)
	Log("dying")
	SetRestrained(False)
	EnableAI(True, False)
	StartTimer(5.0, 0)
EndEvent

Event OnDeath(Actor akKiller)
	Log("died")
EndEvent

Event OnTimer(int aiTimerID)
	If !Is3DLoaded()
		Log("not loaded yet")
		Return	; OnLoad starts the timer again
	EndIf
	If IsDead()
		Log("found dead")
		EnableAI(True, False)
		Utility.Wait(8.0)
		If IsDead()
			Log("reset")
			Reset(None)
			Utility.Wait(2.0)
		EndIf
		If IsDead()
			Log("still dead, reset while disabled")
			Disable(False)
			Reset(None)
			Enable(False)
			Utility.Wait(2.0)
		EndIf
		If IsDead()
			Log("still dead, resurrect")
			Resurrect()
			Utility.Wait(2.0)
		EndIf
		If IsDead()	; give up on this one and put a new one in its place
			If !IsDisabled()
				Log("still dead, replace")
				PlaceAtMe(GetBaseObject(), 1, False, False, False)
				Disable(False)
				Delete()
			EndIf
			Return
		EndIf
		Log("alive again")
	EndIf
	If Is3DLoaded()
		Freeze()
		StartTimer(5.0, 0)
	EndIf
EndEvent

Function Hush()
	SetValue(Game.GetForm(0x2DA) as ActorValue, 0.0)	; SpeedMult
	SetRestrained(True)
	StopCombat()
EndFunction

Function Freeze()
	Hush()
	EnableAI(False, False)
EndFunction

Function Log(string asText)
	Debug.OpenUserLog("GearTest")
	Debug.TraceUser("GearTest", (self as string) + " " + asText, 0)
EndFunction
