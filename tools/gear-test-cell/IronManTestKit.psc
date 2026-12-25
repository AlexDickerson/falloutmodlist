Scriptname IronManTestKit extends ObjectReference Const
; Dev only. Button in the gear range that hands over what the current test round needs.
; testkit.py writes the compiled script itself, with the round's items as Give() calls.
; Those two lines are examples; the rest matches. Keep both in step.

Event OnActivate(ObjectReference akActionRef)
	Actor player = Game.GetPlayer()
	If akActionRef != player
		Return
	EndIf
	Debug.Notification("Test kit: <round>")
	ActorValue carry = Game.GetForm(0x2DC) as ActorValue		; CarryWeight
	If player.GetValue(carry) < 5000.0
		player.ModValue(carry, 5000.0)
	EndIf
	Int added = 0
	Int missing = 0
	Int got = Give(player, "ExampleGun.esp", 0x000F99, 1, "Example gun")
	; ...one block like this per item
	If got < 0
		missing += 1
	Else
		added += got
	EndIf
	Debug.Notification("Test kit ready. Items added: " + added)
	If missing > 0
		Debug.Notification("Test kit: items not found: " + missing)
	EndIf
EndEvent

; 1 when it added something, 0 when the player already has enough, -1 when it isn't in the game
Int Function Give(Actor akPlayer, String asPlugin, Int aiForm, Int aiCount, String asLabel)
	Form item = Game.GetFormFromFile(aiForm, asPlugin)
	If item == None
		Log("not found: " + asLabel)
		Return -1
	EndIf
	Int short = aiCount - akPlayer.GetItemCount(item)
	If short <= 0
		Return 0
	EndIf
	akPlayer.AddItem(item, short, True)
	Return 1
EndFunction

Function Log(String asText)
	Debug.OpenUserLog("TestKit")
	Debug.TraceUser("TestKit", asText)
EndFunction
