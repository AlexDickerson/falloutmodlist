Scriptname IronManRangeMeter extends Actor Const
{Says how much health a long range target lost and how far away it is, then heals it.
Reads three times a second, so pellets and bursts that land together show as one number.
longrange.py holds the same code as instructions and writes the .pex. Change both together.}

Event OnInit()
	StartTimer(0.3, 0)
EndEvent

Event OnLoad()
	StartTimer(0.3, 0)
EndEvent

Event OnTimer(int aiTimerID)
	If !Is3DLoaded()
		Return
	EndIf
	If !IsDead()
		ActorValue health = Game.GetForm(0x2D4) as ActorValue
		float lost = GetBaseValue(health) - GetValue(health)
		If lost > 0.5
			RestoreValue(health, lost)
			int metres = ((GetPositionX() - 384.0) / 70.0 + 0.5) as int
			Debug.Notification(metres + " m: " + ((lost + 0.5) as int) + " damage")
		EndIf
	EndIf
	StartTimer(0.3, 0)
EndEvent
