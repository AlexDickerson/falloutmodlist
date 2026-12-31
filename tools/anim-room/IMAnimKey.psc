Scriptname IMAnimKey extends ObjectReference Const
IMAnimDesk Property Desk Auto Const
int Property Mode Auto Const
Event OnEquipped(Actor who)
    if who == Game.GetPlayer()
        Desk.Nearby(Mode)
    endif
EndEvent
