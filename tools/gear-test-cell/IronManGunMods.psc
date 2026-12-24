Scriptname IronManGunMods extends ObjectReference Const
; Dev only. Button in the gear range that hands over every loose mod for the gun in hand.
; modbutton.py writes the compiled script itself; keep both in step.

Event OnActivate(ObjectReference akActionRef)
	Actor player = Game.GetPlayer()
	If akActionRef != player
		Return
	EndIf
	Weapon gun = player.GetEquippedWeapon()
	If gun == None
		Debug.Notification("Equip a gun first.")
		Return
	EndIf
	; Two lists in the same order: the guns, and for each gun a list of its mods.
	Int index = (Game.GetFormFromFile(0x802, "GearTestMods.esp") as FormList).Find(gun)
	If index < 0
		Debug.Notification("No loose mods found for this weapon.")
		Return
	EndIf
	FormList mods = (Game.GetFormFromFile(0x803, "GearTestMods.esp") as FormList).GetAt(index) as FormList
	Debug.Notification("Adding mods for this gun...")
	Int added = 0
	index = 0
	While index < mods.GetSize()
		Form item = mods.GetAt(index)
		If player.GetItemCount(item) == 0
			player.AddItem(item, 1, True)
			added += 1
		EndIf
		index += 1
	EndWhile
	Debug.Notification("Mods added: " + added)
EndEvent
