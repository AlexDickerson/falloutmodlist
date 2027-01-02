Scriptname IMAnimSubject extends Actor
int Property selection Auto
Weapon last
bool moving
Idle Property DirectClip Auto
bool Property Accepted Auto

Event OnLoad()
    moving = false
    SetRestrained(true)
    SetAngle(0, 0, 180)
    RegisterForAnimationEvent(self, "weaponFire")
    StartTimer(1.0, 100)
EndEvent

Event OnAnimationEvent(ObjectReference source, string signal)
    if source == self && signal == "weaponFire"
        (Game.GetFormFromFile(0x891, "IronManAnimRoom.esp") as GlobalVariable).Mod(1)
    endif
EndEvent

Event OnCombatStateChanged(Actor target, int stateNow)
    if stateNow != 0
        StopCombat()
        SetRestrained(true)
    endif
EndEvent

Weapon Function Selected(int n)
    if n == 0
        return Game.GetForm(0x463f) as Weapon
    elseif n == 1
        return Game.GetForm(0x14831c) as Weapon
    elseif n == 2
        return Game.GetForm(0x4822) as Weapon
    elseif n == 3
        return Game.GetFormFromFile(0x801, "IronManAnimWeapons.esp") as Weapon
    elseif n == 4
        return Game.GetFormFromFile(0x802, "IronManAnimWeapons.esp") as Weapon
    elseif n == 5
        return Game.GetForm(0x33fe0) as Weapon
    elseif n == 6
        return Game.GetForm(0xe7ab9) as Weapon

    elseif n == 8
        return Game.GetFormFromFile(0x001fa5, "IronManGuns.esp") as Weapon
    elseif n == 9
        return Game.GetFormFromFile(0x0bc808, "IronManGuns.esp") as Weapon
    elseif n == 10
        return Game.GetFormFromFile(0x140800, "IronManGuns.esp") as Weapon
    elseif n == 11
        return Game.GetFormFromFile(0x010015, "IronManGuns.esp") as Weapon
    elseif n == 12
        return Game.GetFormFromFile(0x00f001, "IronManGuns.esp") as Weapon
    endif
    return None
EndFunction

Function Arm()
    Weapon gun = Selected(selection)
    if !gun && selection != 7
        Debug.Notification("Weapon unavailable")
        return
    endif
    if last && last != gun
        UnequipItem(last, false, true)
        RemoveItem(last, GetItemCount(last), true)
    endif
    last = gun
    if gun
        if GetItemCount(gun) == 0
            AddItem(gun, 1, true)
        endif
        Ammo rounds = gun.GetAmmo()
        if rounds && GetItemCount(rounds) < 50
            AddItem(rounds, 300, true)
        endif
        EquipItem(gun, false, true)
    else
        UnequipItem(Game.GetForm(0x463f), false, true)
    endif
    SetAlert()
    DrawWeapon()
EndFunction

Function Act(int id)
    if PlayIdleAction(Game.GetForm(id) as Action, GetLinkedRef())
        (Game.GetFormFromFile(0x892, "IronManAnimRoom.esp") as GlobalVariable).Mod(1)
    endif
EndFunction

Function Aim()
    SetAlert()
    DrawWeapon()
    Utility.Wait(0.6)
    Act(0x4a57)
EndFunction

Function Shoot()
    Weapon w = GetEquippedWeapon()
    if w && w.GetAmmo()
        Act(0x4a5a)
        ; The animation fires the weapon. A separate Weapon.Fire would add another projectile.
    endif
EndFunction

Event OnTimer(int n)
    if !Is3DLoaded() || IsDead()
        return
    endif
    if n == 101
        Accepted = PlayIdle(DirectClip)
    elseif n == 100
        Arm()
    elseif n == 0
        Act(0x4a58)
        Act(0x13002)
    elseif n == 1 || n == 5 || n == 6
        if moving
            return
        endif
        moving = true
        SetRestrained(false)
        float speed = 0.3
        if n == 5
            speed = 80.0
        elseif n == 6
            speed = 100.0
            Act(0x3b4a7)
        endif
        PathToReference(GetLinkedRef(), speed)
        if n == 6
            Act(0x13219)
        endif
        SetRestrained(true)
        moving = false
    elseif n == 2
        Aim()
    elseif n == 3
        Shoot()
    elseif n == 4
        Act(0x60e4d)
    elseif n == 7
        Act(0x959fc)
        Utility.Wait(0.6)
        Act(0x959fe)
    elseif n == 8 || n == 9
        SetRestrained(false)
        StartSneaking()
        Act(0x13007)
        if n == 9
            Aim()
        endif
        Utility.Wait(2.0)
        SetRestrained(true)
    elseif n == 10
        Act(0x4a58)
        Utility.Wait(0.4)
        Shoot()
    elseif n == 11
        Act(0x4a5c)
        Utility.Wait(0.6)
        Act(0x13454)
    elseif n == 12
        Act(0x4a56)
    elseif n == 13
        SetAlert()
        DrawWeapon()
        Act(0x132af)
    elseif n == 14
        SetAlert(false)
        Act(0x46baf)
    elseif n == 15
        if selection >= 5 && selection <= 7
            Act(0x13005)
        else
            Act(0x4a59)
        endif
    elseif n == 16
        AddItem(Game.GetForm(0xeebed), 1, true)
        EquipItem(Game.GetForm(0xeebed), false, true)
        Act(0x4e32)
    elseif n == 17
        SetRestrained(false)
        Act(0x13006)
        Utility.Wait(0.6)
        Act(0x937f5)
        SetRestrained(true)
    elseif n >= 18 && n < 24
        SetAnimationVariableInt("iHitBodyPart", n - 18)
        Act(0x1abc86)
    elseif n >= 24 && n < 28
        DamageValue(Game.GetForm(0x36e + n - 24) as ActorValue, 1000)
        AttemptAnimationSetSwitch()
    elseif n == 28
        int i = 0
        while i < 4
            RestoreValue(Game.GetForm(0x36e + i) as ActorValue, 1000)
            i += 1
        endwhile
        AttemptAnimationSetSwitch()
    elseif n == 29
        Kill()
    endif
EndEvent
