Scriptname IronManQuickStart extends Quest Const
; Dev only. Takes a new game straight to a test room. See quickstart.py and README.md.
; IronManQuickStart.esp keeps SKK Fast Start from starting. This script lets the prologue set
; itself up, ends it, and leaves the main quest where a normal start leaves it: outside the
; vault, with MQ102 at stage 10.
; quickstart.py writes the compiled script itself; keep both in step.

Event OnQuestInit()
	Log("started")
	Quest MQ101 = Game.GetFormFromFile(0x01ED86, "Fallout4.esm") as Quest
	Quest MQ102 = Game.GetFormFromFile(0x01CC2A, "Fallout4.esm") as Quest
	If MQ101.GetStage() > 0 || MQ102.GetStage() > 0 || MQ101.IsCompleted()
		Log("not a new game, nothing done")
		Return
	EndIf

	; The game's own prologue has to run first. It moves the player out of the loading screen,
	; and no script gets any time until something does.
	Actor player = Game.GetPlayer()
	Int count = 0
	While !MQ101.IsRunning()
		If count >= 40
			Log("the prologue isn't running, nothing done")
			Return
		EndIf
		Utility.Wait(0.25)
		count += 1
	EndWhile

	; Without the sink the prologue can't seat the player at the mirror.
	Log("prologue running")
	(MQ101.GetAlias(79) as ReferenceAlias).GetReference().Disable()
	; The prologue switches this sound marker on right after the sink.
	ObjectReference ready = Game.GetFormFromFile(0x1EB9AA, "Fallout4.esm") as ObjectReference
	count = 0
	While ready.IsDisabled() && count < 240
		Utility.Wait(0.25)
		count += 1
	EndWhile
	If count >= 240
		Log("the prologue never finished setting up, going on anyway")
	EndIf
	Utility.Wait(2.0)		; its last steps take 1 second
	If player.GetSitState() != 0
		Log("the player is seated")
	EndIf

	; What SKK Fast Start does to end the prologue.
	MQ101QuestScript prologue = MQ101 as MQ101QuestScript
	InputEnableLayer layer = prologue.MQ101EnableLayer
	If layer != None
		layer.EnablePlayerControls()
		layer.EnableZKey()
		layer.Delete()
	EndIf
	prologue.UnregisterForAllEvents()
	prologue.CancelTimer(10)
	prologue.CancelTimer(30)
	prologue.CancelTimer(50)
	prologue.CancelTimer(99)
	MQ101.CompleteQuest()
	MQ101.Stop()
	ready.Disable()
	(Game.GetFormFromFile(0x1A71FC, "Fallout4.esm") as ImageSpaceModifier).Remove()		; CharGenCameraImod
	(Game.GetFormFromFile(0x1E9902, "Fallout4.esm") as ImageSpaceModifier).Remove()		; CharGenMirrorImod
	player.SetHasCharGenSkeleton(False)
	Weather.EnableAmbientParticles(True)
	Game.SetInCharGen(False, False, False)
	Game.SetCharGenHUDMode(0)
	Log("prologue stopped")

	ObjectReference start = Game.GetFormFromFile(0x801, "IronManQuickStart.esp") as ObjectReference	; --marker
	If start == None
		start = Game.GetFormFromFile(0x801, "IronManQuickStart.esp") as ObjectReference
	EndIf
	player.MoveTo(start)
	Log("moved")
	Utility.Wait(0.1)
	player.WaitFor3DLoad()
	Log("loaded")
	If player.GetParentCell() != start.GetParentCell()
		Log("in the wrong cell, moving again")
		player.MoveTo(start)
		Utility.Wait(0.1)
		player.WaitFor3DLoad()
	EndIf
	Game.FadeOutGame(False, True, 0.0, 1.0)
	Log("arrived")
	Utility.Wait(1.0)

	If (Game.GetFormFromFile(0x802, "IronManQuickStart.esp") as Message).Show() == 1
		RunCommand("player.sexchange")
		Utility.Wait(2.0)
		If player.GetActorBase().GetSex() != 1
			Log("still male")
			Debug.Notification("Quick start: couldn't switch to female. Try player.sexchange in the console.")
		EndIf
	EndIf

	; Strength 2C2 to Luck 2C8
	Int id = 0x2C2
	While id <= 0x2C8
		player.SetValue(Game.GetForm(id) as ActorValue, 10.0)
		id += 1
	EndWhile
	player.RemoveAllItems()
	player.AddItem(Game.GetFormFromFile(0xF9C, "SKKFastStartNewGame.esp"), 1, True)		; what SKK gives
	player.EquipItem(Game.GetFormFromFile(0x01EED7, "Fallout4.esm"), False, True)			; vault suit
	player.EquipItem(Game.GetFormFromFile(0x021B3B, "Fallout4.esm"), False, True)			; Pip-Boy
	player.SetValue(Game.GetForm(0x2DC) as ActorValue, 100000.0)							; CarryWeight
	; quickstart.py adds one line per ammo type from gear.json here, such as:
	player.AddItem(Game.GetFormFromFile(0x01F276, "Fallout4.esm"), 1000, True)			; 10mm
	Log("character ready")

	(Game.GetFormFromFile(0x38, "Fallout4.esm") as GlobalVariable).SetValue(9.0)			; GameHour
	(Game.GetFormFromFile(0x3A, "Fallout4.esm") as GlobalVariable).SetValue(20.0)			; TimeScale
	(Game.GetFormFromFile(0x0D34DC, "Fallout4.esm") as Quest).SetStage(1000)				; MQ101Vault111
	(Game.GetFormFromFile(0x800, "SKKFastStartNewGame.esp") as Quest).Start()				; opens the vault
	MQ102.Start()
	MQ102.SetStage(10)
	If MQ102.GetStageDone(10)
		Log("done, MQ102 at stage 10")
	Else
		Log("MQ102 did not reach stage 10")
	EndIf
EndEvent

Function Log(String asText)
	Debug.OpenUserLog("QuickStart")
	Debug.TraceUser("QuickStart", asText)
EndFunction

; In Console Bridge.
Bool Function RunCommand(String asCommand) Global Native
