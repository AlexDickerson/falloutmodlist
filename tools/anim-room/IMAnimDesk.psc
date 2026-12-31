Scriptname IMAnimDesk extends ObjectReference
Actor[] Property Row Auto Const
Keyword[] Property Sets Auto Const
ObjectReference[] Property Starts Auto Const
ObjectReference[] Property Ends Auto Const
int offset = 0
int team = 0
int gun = 0
int task = 0
int current = 0
bool busy
bool changed
bool looping
bool direct
int clip = 0

string Function SetTitle(int n)
    if n == 0
        return "Reference"
    elseif n == 1
        return "June 2022"
    elseif n == 2
        return "Better 3rd Person"
    elseif n == 3
        return "MLVic"
    elseif n == 4
        return "MGS"
    elseif n == 5
        return "ADS F"
    elseif n == 6
        return "ADS H"
    elseif n == 7
        return "Hit"
    elseif n == 8
        return "MT Hit"
    elseif n == 9
        return "June 2022 player"
    elseif n == 10
        return "Better player"
    elseif n == 11
        return "MLVic player"
    elseif n == 12
        return "MGS player"
    endif
    return "Off"
EndFunction

string Function Title(int n)
    if n == 0
        return "Idle"
    elseif n == 1
        return "Walk"
    elseif n == 2
        return "Aim"
    elseif n == 3
        return "Single shot"
    elseif n == 4
        return "Idle variation"
    elseif n == 5
        return "Run"
    elseif n == 6
        return "Sprint"
    elseif n == 7
        return "Turn"
    elseif n == 8
        return "Sneak"
    elseif n == 9
        return "Sneaking aim"
    elseif n == 10
        return "Hip fire"
    elseif n == 11
        return "Automatic"
    elseif n == 12
        return "Reload"
    elseif n == 13
        return "Draw"
    elseif n == 14
        return "Holster"
    elseif n == 15
        return "Melee"
    elseif n == 16
        return "Grenade"
    elseif n == 17
        return "Jump and land"
    elseif n == 18
        return "Flinch head"
    elseif n == 19
        return "Flinch torso"
    elseif n == 20
        return "Flinch left arm"
    elseif n == 21
        return "Flinch right arm"
    elseif n == 22
        return "Flinch left leg"
    elseif n == 23
        return "Flinch right leg"
    elseif n == 24
        return "Injure left arm"
    elseif n == 25
        return "Injure right arm"
    elseif n == 26
        return "Injure left leg"
    elseif n == 27
        return "Injure right leg"
    elseif n == 28
        return "Heal limbs"
    elseif n == 29
        return "Die"
    endif
    return "Off"
EndFunction

string Function GunTitle(int n)
    if n == 0
        return "Assault rifle"
    elseif n == 1
        return "Combat shotgun"
    elseif n == 2
        return "10mm pistol"
    elseif n == 3
        return "Minigun"
    elseif n == 4
        return "Missile launcher"
    elseif n == 5
        return "Machete"
    elseif n == 6
        return "Sledgehammer"
    elseif n == 7
        return "Unarmed"
    elseif n == 8
        return "Browning Hi-Power"
    elseif n == 9
        return "M1911"
    elseif n == 10
        return "PPSh-41"
    elseif n == 11
        return "Remington 870"
    elseif n == 12
        return "M4A1"
    endif
    return "Off"
EndFunction

int Function Lane(int i)
    if i == 0
        return 0
    endif
    return 1 + (i - 1 + offset) % Sets.Length
EndFunction

IMAnimSubject Function Member(int i)
    return Row[team * Starts.Length + i] as IMAnimSubject
EndFunction

Event OnCellAttach()
    Utility.Wait(3.0)
    ShowRow()
EndEvent

Function ShowRow()
    int i = 1
    string line = "1 Reference"
    while i < Starts.Length
        if i == 4 || i == 8 || i == 11
            Debug.Notification(line)
            line = ""
        endif
        line += "   " + (i + 1) + " " + SetTitle(Lane(i))
        i += 1
    endwhile
    Debug.Notification(line)
EndFunction

Function Rebuild(int old)
    int i = 0
    while i < Starts.Length
        Row[old * Starts.Length + i].Disable()
        i += 1
    endwhile
    i = 0
    while i < Starts.Length
        IMAnimSubject a = Member(Lane(i))
        a.Reset()
        if current != 0 || changed
            int idx = 0
            while idx < Sets.Length
                a.ResetKeyword(Sets[idx])
                idx += 1
            endwhile
        endif
        a.MoveTo(Starts[i])
        a.SetLinkedRef(Ends[i])
        a.SetAngle(0, 0, 180)
        a.selection = gun
        a.Enable()
        i += 1
    endwhile
    ShowRow()
EndFunction

Function Change(Actor a, int pick)
    if !a || !a.Is3DLoaded() || a.IsDead() || a == Game.GetPlayer() || a.GetRace() != Game.GetForm(0x13746)
        return
    endif
    if a.HasKeyword(Game.GetForm(0x1abc07) as Keyword) || a.HasKeyword(Game.GetForm(0x10c3ce) as Keyword) || a.HasKeyword(Game.GetForm(0x6b508) as Keyword)
        return
    endif
    int j = 0
    while j < Sets.Length
        if a.HasKeyword(Sets[j])
            a.RemoveKeyword(Sets[j])
        endif
        j += 1
    endwhile
    if pick > 0
        a.AddKeyword(Sets[pick - 1])
    endif
    a.AttemptAnimationSetSwitch()
EndFunction

Function Nearby(int mode)
    if busy
        return
    endif
    busy = true
    int i = 0
    (Game.GetFormFromFile(0x893, "IronManAnimRoom.esp") as GlobalVariable).Mod(1)
    current = (current + 1) % Starts.Length
    int pick = current
    Actor player = Game.GetPlayer()
    if player.GetParentCell() == GetParentCell()
        changed = true
        i = 1
        while i < Starts.Length
            if mode == 1
                pick = i
            endif
            Change(Member(i), pick)
            i += 1
        endwhile
    else
        ObjectReference[] refs = player.FindAllReferencesWithKeyword(Game.GetForm(0x2cb72), 2400)
        int index = 0
        while i < refs.Length
            Actor a = refs[i] as Actor
            if a && (a.IsInFaction(Game.GetForm(0x1cbed) as Faction) || a.IsInFaction(Game.GetForm(0x58303) as Faction))
                if mode == 1
                    pick = 1 + index % Sets.Length
                endif
                Change(a, pick)
                index += 1
            endif
            i += 1
        endwhile
    endif
    if mode == 1
        Debug.Notification("Spread animation sets")
    else
        Debug.Notification("Live: " + SetTitle(current))
    endif
    busy = false
EndFunction

Function Browse(int number)
    int size = IMAnimIndex.Count()
    clip = (number + size) % size
    Debug.Notification(clip + " / " + IMAnimIndex.Caption(clip))
EndFunction

Function Preview(int number, int only = 0)
    if number < 0 || number >= IMAnimIndex.Count()
        return
    endif
    Browse(number)
    int[] picks = IMAnimIndex.Clips(clip)
    int i = 0
    while i < picks.Length
        int id = picks[i] - 1
        if id >= 0 && (only == 0 || only == i + 1)
            IMAnimSubject a = Member(i + 1)
            a.DirectClip = Game.GetFormFromFile(0x800 + id % 1800, "IronManClips" + (id / 1800) + ".esp") as Idle
            a.Accepted = false
        endif
        i += 1
    endwhile
    i = 0
    while i < picks.Length
        if picks[i] > 0 && (only == 0 || only == i + 1)
            Member(i + 1).StartTimer(0.15, 101)
        endif
        i += 1
    endwhile
    Utility.Wait(0.8)
    int ok = 0
    i = 0
    while i < picks.Length
        if picks[i] > 0 && (only == 0 || only == i + 1) && Member(i + 1).Accepted
            ok += 1
        endif
        i += 1
    endwhile
    (Game.GetFormFromFile(0x890, "IronManAnimRoom.esp") as GlobalVariable).SetValue(ok)
    Debug.Notification("Direct requests accepted: " + ok)
    if direct
        StartTimer(4.0)
    endif
EndFunction

Function Run()
    int i = 0
    Debug.Notification(Title(task) + " / " + GunTitle(gun))
    while i < Starts.Length
        Member(i).StartTimer(0.2, task)
        i += 1
    endwhile
    if looping
        StartTimer(5.0)
    endif
EndFunction

Event OnTimer(int n)
    if !busy && Game.GetPlayer().GetParentCell() == GetParentCell()
        if direct
            Preview(clip)
        elseif looping
            Run()
        endif
    endif
EndEvent

Function ActionNumber(int number)
    if number >= 0 && number < 30 && !busy
        task = number
        Press(11)
    endif
EndFunction

Function WeaponNumber(int number)
    if number >= 0 && number < 13 && !busy
        gun = (number + 12) % 13
        Press(9)
    endif
EndFunction

Function Press(int n)
    if busy
        return
    endif
    if n == 6
        Nearby(0)
        return
    endif
    busy = true
    int i = 0
    int old = team
    if n < 16
        direct = false
    else
        looping = false
    endif
    if n <= 3
        task = n
        Run()
    elseif n == 4 || n == 5 || n == 7 || n == 8
        looping = false
        if n == 4
            offset = (offset + 1) % Sets.Length
        elseif n == 5
            offset = 0
            gun = 0
            task = 0
        elseif n == 7
            team = 2 * (team / 2) + (team + 1) % 2
        else
            team = (team + 2) % 4
        endif
        Rebuild(old)
    elseif n == 9 || n == 14
        gun = (gun + 1) % 13
        if n == 14
            gun = (gun + 11) % 13
        endif
        Debug.Notification(GunTitle(gun))
        while i < Starts.Length
            Member(i).selection = gun
            Member(i).StartTimer(0.15, 100)
            i += 1
        endwhile
    elseif n == 10 || n == 13
        task = (task + 1) % 30
        if n == 13
            task = (task + 28) % 30
        endif
        Debug.Notification(Title(task))
    elseif n == 11
        Run()
    elseif n == 12
        looping = !looping
        Debug.Notification("Repeat " + looping)
        if looping
            Run()
        endif
    elseif n == 15
        while i < 2
            Form item = Game.GetFormFromFile(0x880 + i, "IronManAnimRoom.esp")
            Game.GetPlayer().AddItem(item, 200, true)
            Game.GetPlayer().MarkItemAsFavorite(item, i)
            i += 1
        endwhile
        Debug.Notification("1 cycle / 2 spread. Test save only.")
    elseif n == 16
        Preview(clip)
    elseif n == 17
        Browse(clip + 1)
    elseif n == 18
        Browse(clip - 1)
    elseif n == 19
        Browse(clip + 25)
    elseif n == 20
        Browse(clip - 25)
    elseif n == 21
        direct = !direct
        Debug.Notification("Direct repeat " + direct)
        if direct
            Preview(clip)
        endif
    endif
    busy = false
EndFunction
