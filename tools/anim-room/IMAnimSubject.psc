Scriptname IMAnimSubject extends Actor

Event OnLoad()
    SetRestrained(true)
    SetAngle(0, 0, 180)
    StartTimer(1.0, 100)
EndEvent

Event OnCombatStateChanged(Actor target, int stateNow)
    if stateNow != 0
        StopCombat()
        SetRestrained(true)
    endif
EndEvent

Function Report(string msg)
    Debug.OpenUserLog("IMAnim")
    Debug.TraceUser("IMAnim", self + " " + msg + " y=" + GetPositionY() + " drawn=" + IsWeaponDrawn() + " combat=" + IsInCombat() + " gun=" + GetEquippedWeapon() + " ammo=" + GetItemCount(Game.GetForm(0x1f278)))
EndFunction

Event OnTimer(int n)
    if !Is3DLoaded() || IsDead()
        return
    endif
    if n == 100
        EquipItem(Game.GetForm(0x463f), false, true)
        SetAlert()
        DrawWeapon()
    elseif n == 0
        PlayIdleAction(Game.GetForm(0x4a58) as Action)
        PlayIdleAction(Game.GetForm(0x13002) as Action)
    elseif n == 1
        SetRestrained(false)
        bool moved = PathToReference(GetLinkedRef(), 0.3)
        SetRestrained(true)
        Report("walk=" + moved)
    elseif n == 2
        SetAlert()
        DrawWeapon()
        Utility.Wait(0.6)
        Report("aim=" + PlayIdleAction(Game.GetForm(0x4a57) as Action, GetLinkedRef()))
    elseif n == 3
        PlayIdleAction(Game.GetForm(0x4a5a) as Action, GetLinkedRef())
        GetEquippedWeapon().Fire(self)
    endif
    Utility.Wait(0.7)
    Report("action=" + n + " sighted=" + GetAnimationVariableBool("bAimActive"))
EndEvent
