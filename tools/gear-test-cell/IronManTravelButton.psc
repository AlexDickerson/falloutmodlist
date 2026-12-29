Scriptname IronManTravelButton extends ObjectReference Const
{Fast travels the player to the linked map marker.
longrange.py holds the same code as instructions and writes the .pex. Change both together.}

Event OnActivate(ObjectReference akActionRef)
	If akActionRef == Game.GetPlayer()
		Game.FastTravel(GetLinkedRef())
	EndIf
EndEvent
