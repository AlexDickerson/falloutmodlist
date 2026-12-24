Scriptname SAS:AmmoSwapQuest extends ReferenceAlias

Event OnEquipped(Actor akActor)
  Debug.Notification("Something equipped")

  ObjectReference equippedWeapon = akActor as ObjectReference

  If equippedWeapon != None
      Debug.Notification("Equipped weapon found")

      Debug.Notification("FormID: " + equippedWeapon.GetBaseObject().GetFormID() as String)
  EndIf
EndEvent