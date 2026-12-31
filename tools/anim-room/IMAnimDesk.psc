Scriptname IMAnimDesk extends ObjectReference
Actor[] Property Row Auto Const
Keyword[] Property Sets Auto Const
ObjectReference[] Property Starts Auto Const
int offset = 0
bool busy

int Function Lane(int i)
    if i == 0
        return 0
    endif
    return 1 + (i - 1 + offset) % Sets.Length
EndFunction

Function Rebuild()
    int i = 0
    while i < Row.Length
        Row[i].Disable()
        Row[i].Reset()
        i += 1
    endwhile
    i = 0
    while i < Row.Length
        Actor a = Row[Lane(i)]
        a.MoveTo(Starts[i])
        a.SetAngle(0, 0, 180)
        a.Enable()
        i += 1
    endwhile
    Debug.Notification("First after reference: set " + (offset + 1))
EndFunction

Function LiveSwap()
    int i = 1
    while i < Row.Length
        Actor a = Row[i]
        if a.Is3DLoaded() && !a.IsDead()
            int j = 0
            while j < Sets.Length
                if a.HasKeyword(Sets[j])
                    a.RemoveKeyword(Sets[j])
                endif
                j += 1
            endwhile
            a.AddKeyword(Sets[Lane(i) - 1])
            a.AttemptAnimationSetSwitch()
        endif
        i += 1
    endwhile
    Debug.Notification("Live keyword test. Reset before comparing.")
EndFunction

Function Press(int n)
    if busy
        return
    endif
    busy = true
    int i = 0
    if n == 4 || n == 6
        offset = (offset + 1) % Sets.Length
        if n == 4
            Rebuild()
        else
            LiveSwap()
        endif
    elseif n == 5
        offset = 0
        Rebuild()
    else
        while i < Row.Length
            (Row[i] as IMAnimSubject).StartTimer(0.15, n)
            i += 1
        endwhile
    endif
    busy = false
EndFunction
