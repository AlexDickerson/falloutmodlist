Scriptname IMAnimButton extends ObjectReference Const
IMAnimDesk Property Desk Auto Const
int Property Choice Auto Const
Event OnActivate(ObjectReference who)
    Desk.Press(Choice)
EndEvent
