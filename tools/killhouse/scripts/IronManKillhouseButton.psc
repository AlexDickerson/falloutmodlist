Scriptname IronManKillhouseButton extends ObjectReference Const
{One push button. It either starts a run or takes the player somewhere.}

IronManKillhouse Property Killhouse Auto Const
Int Property Team = 0 Auto Const
{0 clears the house, 1 is raiders, 2 is Gunners.}
ObjectReference Property Destination Auto Const
{When set, the button moves the player there and does nothing else.}

Event OnActivate(ObjectReference akActionRef)
	If akActionRef != Game.GetPlayer()
		Return
	EndIf
	If Destination
		akActionRef.MoveTo(Destination)
	Else
		Killhouse.Run(Team)
	EndIf
EndEvent
