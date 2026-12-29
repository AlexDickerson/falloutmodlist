Scriptname IronManRangeButton extends ObjectReference Const
{Its linked reference decides what it does: an actor is traded with, anything else is a place to go.
longrange.py holds the same code as instructions and writes the .pex. Change both together.}

Event OnActivate(ObjectReference akActionRef)
	If akActionRef == Game.GetPlayer()
		ObjectReference link = GetLinkedRef()
		Actor vendor = link as Actor
		If vendor
			Form caps = Game.GetForm(0xF)
			If Game.GetPlayer().GetItemCount(caps) < 2000
				Game.GetPlayer().AddItem(caps, 2000, True)
			EndIf
			vendor.ShowBarterMenu()
		Else
			Game.GetPlayer().MoveTo(link)
		EndIf
	EndIf
EndEvent
