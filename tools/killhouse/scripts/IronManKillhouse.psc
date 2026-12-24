Scriptname IronManKillhouse extends ObjectReference
{Runs the killhouse. Sits on a hidden object in the control room; the buttons call it.
It never starts a fight: enemies are put in place and left to notice the player.}

Actor[] Property Raiders Auto Const Mandatory
Actor[] Property Gunners Auto Const Mandatory
Int Property InHouse Auto Const Mandatory
{The first this many of each group stand in the house. The rest hold the outpost.}
ObjectReference Property HouseDoor Auto Const Mandatory

Float Property Settle = 15.0 Auto Const
{Seconds between clearing the house and filling it. The awareness plugin can remember
the last run for up to 15 seconds.}

Bool busy
Bool contact
Bool finished
Float started

Function Run(Int aiGroup)
	If busy
		Debug.Notification("Killhouse: still getting ready.")
		Return
	EndIf
	busy = True
	Clear(Raiders)
	Clear(Gunners)
	HouseDoor.SetOpen(False)
	If aiGroup == 0
		Debug.Notification("Killhouse: cleared.")
	Else
		Debug.Notification("Killhouse: ready in " + (Settle as Int) + " seconds.")
		Utility.Wait(Settle)
		contact = False
		finished = False
		If aiGroup == 1
			Place(Raiders)
			Debug.Notification("Killhouse: raiders are in place.")
		Else
			Place(Gunners)
			Debug.Notification("Killhouse: Gunners are in place.")
		EndIf
	EndIf
	busy = False
EndFunction

Function Clear(Actor[] akGroup)
	Int i = 0
	While i < akGroup.Length
		UnregisterForRemoteEvent(akGroup[i], "OnCombatStateChanged")
		UnregisterForRemoteEvent(akGroup[i], "OnDeath")
		akGroup[i].StopCombat()
		akGroup[i].Disable()
		i += 1
	EndWhile
EndFunction

Function Place(Actor[] akGroup)
	Int i = 0
	While i < akGroup.Length
		Actor who = akGroup[i]
		who.Reset()	; back to life, home and with fresh gear
		who.Enable()
		If who.IsDead()
			who.Resurrect()
		EndIf
		who.MoveToMyEditorLocation()
		RegisterForRemoteEvent(who, "OnCombatStateChanged")
		RegisterForRemoteEvent(who, "OnDeath")
		i += 1
	EndWhile
EndFunction

Event Actor.OnCombatStateChanged(Actor akSender, Actor akTarget, Int aeCombatState)
	If !contact && aeCombatState == 1 && akTarget == Game.GetPlayer()
		contact = True
		started = Utility.GetCurrentRealTime()
	EndIf
EndEvent

Event Actor.OnDeath(Actor akSender, Actor akKiller)
	If !busy && !finished && (Cleared(Raiders) || Cleared(Gunners))
		finished = True
		If contact
			Debug.Notification("Killhouse: house clear, " + ((Utility.GetCurrentRealTime() - started) as Int) + " seconds after first contact.")
		Else
			Debug.Notification("Killhouse: house clear, and nobody saw you.")
		EndIf
	EndIf
EndEvent

Bool Function Cleared(Actor[] akGroup)
	{True when everybody of an active group who stands in the house is dead.}
	Int i = 0
	While i < InHouse
		If akGroup[i].IsDisabled() || !akGroup[i].IsDead()
			Return False
		EndIf
		i += 1
	EndWhile
	Return True
EndFunction
