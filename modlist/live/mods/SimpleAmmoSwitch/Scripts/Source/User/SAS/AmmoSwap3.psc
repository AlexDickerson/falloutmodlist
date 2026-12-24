Scriptname SAS:AmmoSwap3 extends Actor Native

Event OnItemEquipped(Form akBaseObject, ObjectReference akReference)
  Debug.Notification("Actor equipped something")

  if akBaseObject as Weapon
    Debug.Notification("Test " + akReference.GetBaseObject())
  endIf   

EndEvent

Event OnWeaponDrawn(Form akBaseObject, ObjectReference akReference)
  Debug.Notification("Actor drew a weapon")

  if akBaseObject as Weapon
    Debug.Notification("Test " + akReference.GetBaseObject())
  endIf
EndEvent