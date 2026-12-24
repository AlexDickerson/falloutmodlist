Scriptname IronManQuickStart extends Quest Const
; Dev only. Takes a new game straight to a test room. See quickstart.py and README.md.
; IronManQuickStart.esp sets MQ101Debug to 2, so the prologue quest starts but does nothing,
; and keeps SKK Fast Start from starting. This script then leaves the main quest where a
; normal start leaves it: outside the vault, with MQ102 at stage 10.
; quickstart.py writes the compiled script itself; keep both in step.

Event OnQuestInit()
	Log("started")
	Quest MQ101 = Game.GetFormFromFile(0x01ED86, "Fallout4.esm") as Quest
	Quest MQ102 = Game.GetFormFromFile(0x01CC2A, "Fallout4.esm") as Quest
	If MQ101.GetStage() > 0 || MQ102.GetStage() > 0 || MQ101.IsCompleted()
		Log("not a new game, nothing done")
		Return
	EndIf

	; Nothing before this move may wait: the loading screen stays up, and script time stands
	; still, until something puts the player in a cell.
	Actor player = Game.GetPlayer()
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

	Int count = 0
	While !MQ101.IsRunning() && count < 20
		Utility.Wait(0.25)
		count += 1
	EndWhile
	If MQ101.IsRunning()
		MQ101.CompleteQuest()
		MQ101.Stop()
		Log("prologue stopped")
	EndIf
	Game.SetInCharGen(False, False, False)
	Game.SetCharGenHUDMode(0)
	Game.FadeOutGame(False, True, 0.0, 1.0)
	Log("arrived")
	Utility.Wait(1.0)

	If (Game.GetFormFromFile(0x802, "IronManQuickStart.esp") as Message).Show() == 1
		GardenOfEden2.ExecuteConsoleCommand("sexchange", player)
		Utility.Wait(2.0)
		If player.GetActorBase().GetSex() != 1
			Log("still male")
			Debug.Notification("Quick start: couldn't switch to female. Try player.sexchange in the console.")
		EndIf
	EndIf

	; Strength 2C2 to Luck 2C8
	Int id = 0x2C2
	While id <= 0x2C8
		player.SetValue(Game.GetForm(id) as ActorValue, 5.0)
		id += 1
	EndWhile
	player.RemoveAllItems()
	player.AddItem(Game.GetFormFromFile(0xF9C, "SKKFastStartNewGame.esp"), 1, True)		; what SKK gives
	player.EquipItem(Game.GetFormFromFile(0x01EED7, "Fallout4.esm"), False, True)			; vault suit
	player.EquipItem(Game.GetFormFromFile(0x021B3B, "Fallout4.esm"), False, True)			; Pip-Boy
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
