Scriptname Weap:LL_Inject_Manager extends Quest
{Bulk weapon injection manager using FormLists and Keywords.
No external dependencies - uses only Creation Kit and Papyrus.

SETUP:
1. Create Keyword forms with "WB_Level_XX" naming (e.g., WB_Level_01, WB_Level_10, WB_Level_25)
2. Add keywords to weapons indicating at what level they should be injected
3. Create FormLists containing leveled lists for each faction/category
4. Create FormLists containing weapons to inject into each faction/category
5. Auto-fill the properties below and the system handles the rest
}

;====================================================================================================================
; SETTINGS
;====================================================================================================================

Group Settings
	Bool Property ShowNotifications = True Auto Const
	{Show notification for each weapon injected}
	Bool Property ShowSummary = True Auto Const
	{Show summary notification when injection is complete}
	Bool Property VerboseLogging = False Auto Const
	{Enable detailed debug logging}
EndGroup

;====================================================================================================================
; LEVEL KEYWORDS - Define keywords that indicate player level requirements
;====================================================================================================================

Group LevelKeywords
	Keyword Property WB_Level_01 Auto Const
	{Keyword for level 1 injection}
	Keyword Property WB_Level_05 Auto Const
	{Keyword for level 5 injection}
	Keyword Property WB_Level_10 Auto Const
	{Keyword for level 10 injection}
	Keyword Property WB_Level_15 Auto Const
	{Keyword for level 15 injection}
	Keyword Property WB_Level_20 Auto Const
	{Keyword for level 20 injection}
	Keyword Property WB_Level_25 Auto Const
	{Keyword for level 25 injection}
	Keyword Property WB_Level_30 Auto Const
	{Keyword for level 30 injection}
	Keyword Property WB_Level_35 Auto Const
	{Keyword for level 35 injection}
	Keyword Property WB_Level_40 Auto Const
	{Keyword for level 40 injection}
	Keyword Property WB_Level_50 Auto Const
	{Keyword for level 50 injection}
EndGroup

;====================================================================================================================
; FACTION INJECTION GROUPS - FormLists for weapons and target leveled lists per faction
;====================================================================================================================

; ========== COMMON LISTS ==========
Group CommonLists
	FormList Property WeaponsFor_CommonLists Auto Const
	{FormList of weapons to inject into common leveled lists}
	FormList Property TargetLists_Common Auto Const
	{FormList of common leveled lists (LL_Weapons_Guns_Long, LL_Weapons_Guns_Short, etc.)}
EndGroup

; ========== VENDORS ==========
Group VendorLists
	FormList Property WeaponsFor_Vendors Auto Const
	{FormList of weapons to inject into vendor inventories}
	FormList Property TargetLists_Vendors Auto Const
	{FormList of vendor leveled lists}
EndGroup

; ========== BROTHERHOOD OF STEEL ==========
Group BrotherhoodLists
	FormList Property WeaponsFor_Brotherhood Auto Const
	{FormList of weapons for Brotherhood NPCs}
	FormList Property TargetLists_Brotherhood Auto Const
	{FormList of Brotherhood leveled lists}
EndGroup

; ========== GUNNERS ==========
Group GunnerLists
	FormList Property WeaponsFor_Gunners Auto Const
	{FormList of weapons for Gunner NPCs}
	FormList Property TargetLists_Gunners Auto Const
	{FormList of Gunner leveled lists}
EndGroup

; ========== SYNTHS ==========
Group SynthLists
	FormList Property WeaponsFor_Synths Auto Const
	{FormList of weapons for Synth NPCs}
	FormList Property TargetLists_Synths Auto Const
	{FormList of Synth leveled lists}
EndGroup

; ========== MINUTEMEN ==========
Group MinutemenLists
	FormList Property WeaponsFor_Minutemen Auto Const
	{FormList of weapons for Minutemen NPCs}
	FormList Property TargetLists_Minutemen Auto Const
	{FormList of Minutemen leveled lists}
EndGroup

; ========== RAIDERS ==========
Group RaiderLists
	FormList Property WeaponsFor_Raiders Auto Const
	{FormList of weapons for Raider NPCs}
	FormList Property TargetLists_Raiders Auto Const
	{FormList of Raider leveled lists}
EndGroup

; ========== RAILROAD ==========
Group RailroadLists
	FormList Property WeaponsFor_Railroad Auto Const
	{FormList of weapons for Railroad agents}
	FormList Property TargetLists_Railroad Auto Const
	{FormList of Railroad leveled lists}
EndGroup

; ========== SUPER MUTANTS ==========
Group SupermutantLists
	FormList Property WeaponsFor_Supermutants Auto Const
	{FormList of weapons for Super Mutants (ensure weapons have mutant animations!)}
	FormList Property TargetLists_Supermutants Auto Const
	{FormList of Super Mutant leveled lists}
EndGroup

; ========== TRIGGERMEN ==========
Group TriggermanLists
	FormList Property WeaponsFor_Triggermen Auto Const
	{FormList of weapons for Triggermen}
	FormList Property TargetLists_Triggermen Auto Const
	{FormList of Triggerman leveled lists}
EndGroup

; ========== LEGENDARY LISTS ==========
Group LegendaryLists
	FormList Property WeaponsFor_Legendary Auto Const
	{FormList of weapons that can spawn as legendary items}
	FormList Property TargetLists_Legendary Auto Const
	{FormList of legendary item leveled lists}
EndGroup

; ========== QUEST REWARDS ==========
Group QuestRewardLists
	FormList Property WeaponsFor_QuestRewards Auto Const
	{FormList of weapons available as quest rewards}
	FormList Property TargetLists_QuestRewards Auto Const
	{FormList of quest reward leveled lists}
EndGroup

; ========== DLC: FAR HARBOR ==========
Group FarHarborLists
	FormList Property WeaponsFor_FarHarbor Auto Const
	{FormList of weapons for Far Harbor factions}
	FormList Property TargetLists_FarHarbor Auto Const
	{FormList of Far Harbor leveled lists}
EndGroup

; ========== DLC: NUKA WORLD ==========
Group NukaWorldLists
	FormList Property WeaponsFor_NukaWorld Auto Const
	{FormList of weapons for Nuka World raider factions}
	FormList Property TargetLists_NukaWorld Auto Const
	{FormList of Nuka World leveled lists}
EndGroup

; ========== DLC: AUTOMATRON ==========
Group AutomatronLists
	FormList Property WeaponsFor_Automatron Auto Const
	{FormList of weapons for Automatron robot raiders}
	FormList Property TargetLists_Automatron Auto Const
	{FormList of Automatron leveled lists}
EndGroup

; ========== CUSTOM GROUPS ==========
Group CustomLists1
	FormList Property WeaponsFor_Custom1 Auto Const
	{FormList of weapons for custom group 1}
	FormList Property TargetLists_Custom1 Auto Const
	{FormList of custom leveled lists 1}
EndGroup

Group CustomLists2
	FormList Property WeaponsFor_Custom2 Auto Const
	{FormList of weapons for custom group 2}
	FormList Property TargetLists_Custom2 Auto Const
	{FormList of custom leveled lists 2}
EndGroup

Group CustomLists3
	FormList Property WeaponsFor_Custom3 Auto Const
	{FormList of weapons for custom group 3}
	FormList Property TargetLists_Custom3 Auto Const
	{FormList of custom leveled lists 3}
EndGroup

;====================================================================================================================
; INTERNAL VARIABLES
;====================================================================================================================

int weaponCount = 0
int successCount = 0
int injectionCount = 0

; Keyword-to-level mapping
Keyword[] levelKeywords
int[] levelValues

;====================================================================================================================
; INJECTION LOGIC
;====================================================================================================================

Function InitializeLevelKeywords()
	{Build the keyword-to-level mapping}
	
	levelKeywords = new Keyword[10]
	levelValues = new int[10]
	
	levelKeywords[0] = WB_Level_01
	levelValues[0] = 1
	
	levelKeywords[1] = WB_Level_05
	levelValues[1] = 5
	
	levelKeywords[2] = WB_Level_10
	levelValues[2] = 10
	
	levelKeywords[3] = WB_Level_15
	levelValues[3] = 15
	
	levelKeywords[4] = WB_Level_20
	levelValues[4] = 20
	
	levelKeywords[5] = WB_Level_25
	levelValues[5] = 25
	
	levelKeywords[6] = WB_Level_30
	levelValues[6] = 30
	
	levelKeywords[7] = WB_Level_35
	levelValues[7] = 35
	
	levelKeywords[8] = WB_Level_40
	levelValues[8] = 40
	
	levelKeywords[9] = WB_Level_50
	levelValues[9] = 50
EndFunction

int Function GetWeaponLevel(Weapon weap)
	{Get the level requirement from the weapon's keywords}
	
	If !weap
		Return 1
	EndIf
	
	; Check each level keyword
	int i = 0
	While i < levelKeywords.Length
		If levelKeywords[i] && weap.HasKeyword(levelKeywords[i])
			Return levelValues[i]
		EndIf
		i += 1
	EndWhile
	
	; Default to level 1 if no keyword found
	Return 1
EndFunction

Function ProcessInjectionGroup(FormList weaponList, FormList targetListCollection, String groupName)
	{Process a single injection group - inject all weapons into all target lists}
	
	If !weaponList || !targetListCollection
		Return
	EndIf
	
	int weaponListSize = weaponList.GetSize()
	int targetListSize = targetListCollection.GetSize()
	
	If weaponListSize == 0 || targetListSize == 0
		Return
	EndIf
	
	If VerboseLogging
		Debug.Trace("LL_Inject_Manager: Processing " + groupName + " (" + weaponListSize + " weapons -> " + targetListSize + " lists)")
	EndIf
	
	; Loop through each weapon in the weapon FormList
	int w = 0
	While w < weaponListSize
		Form weaponForm = weaponList.GetAt(w)
		
		If weaponForm
			Weapon weap = weaponForm as Weapon
			LeveledItem weaponLL = weaponForm as LeveledItem
			
			If weap || weaponLL
				; Get the level requirement from keywords
				int level = 1
				If weap
					level = GetWeaponLevel(weap)
				EndIf
				
				; Inject into all target lists
				int t = 0
				While t < targetListSize
					Form targetForm = targetListCollection.GetAt(t)
					LeveledItem targetList = targetForm as LeveledItem
					
					If targetList
						targetList.AddForm(weaponForm, level, 1)
						injectionCount += 1
						
						If VerboseLogging
							String weaponName = ""
							If weap
								weaponName = weap.GetPropertyValue("Full Name") as String
							EndIf
							Debug.Trace("LL_Inject_Manager:   Added " + weaponName + " (Level " + level + ") to list")
						EndIf
					EndIf
					
					t += 1
				EndWhile
				
				weaponCount += 1
				successCount += 1
				
				If ShowNotifications && weap
                    String weaponName = weap.GetPropertyValue("Full Name") as String
					Debug.Notification("Injected: " + weaponName + " [" + groupName + "]")
				EndIf
			EndIf
		EndIf
		
		w += 1
	EndWhile
EndFunction

Function ProcessAllInjections()
	{Process all injection groups}
	
	Debug.Trace("LL_Inject_Manager: Starting injection process...")
	
	weaponCount = 0
	successCount = 0
	injectionCount = 0
	
	; Initialize the keyword mapping
	InitializeLevelKeywords()
	
	; Process each faction/category group
	ProcessInjectionGroup(WeaponsFor_CommonLists, TargetLists_Common, "Common Lists")
	ProcessInjectionGroup(WeaponsFor_Vendors, TargetLists_Vendors, "Vendors")
	ProcessInjectionGroup(WeaponsFor_Brotherhood, TargetLists_Brotherhood, "Brotherhood")
	ProcessInjectionGroup(WeaponsFor_Gunners, TargetLists_Gunners, "Gunners")
	ProcessInjectionGroup(WeaponsFor_Synths, TargetLists_Synths, "Synths")
	ProcessInjectionGroup(WeaponsFor_Minutemen, TargetLists_Minutemen, "Minutemen")
	ProcessInjectionGroup(WeaponsFor_Raiders, TargetLists_Raiders, "Raiders")
	ProcessInjectionGroup(WeaponsFor_Railroad, TargetLists_Railroad, "Railroad")
	ProcessInjectionGroup(WeaponsFor_Supermutants, TargetLists_Supermutants, "Super Mutants")
	ProcessInjectionGroup(WeaponsFor_Triggermen, TargetLists_Triggermen, "Triggermen")
	ProcessInjectionGroup(WeaponsFor_Legendary, TargetLists_Legendary, "Legendary")
	ProcessInjectionGroup(WeaponsFor_QuestRewards, TargetLists_QuestRewards, "Quest Rewards")
	ProcessInjectionGroup(WeaponsFor_FarHarbor, TargetLists_FarHarbor, "Far Harbor")
	ProcessInjectionGroup(WeaponsFor_NukaWorld, TargetLists_NukaWorld, "Nuka World")
	ProcessInjectionGroup(WeaponsFor_Automatron, TargetLists_Automatron, "Automatron")
	ProcessInjectionGroup(WeaponsFor_Custom1, TargetLists_Custom1, "Custom 1")
	ProcessInjectionGroup(WeaponsFor_Custom2, TargetLists_Custom2, "Custom 2")
	ProcessInjectionGroup(WeaponsFor_Custom3, TargetLists_Custom3, "Custom 3")
	
	; Show summary
	If ShowSummary
		Debug.Notification("Weapon Balance: " + successCount + " weapons injected (" + injectionCount + " total injections)")
	EndIf
	
	Debug.Trace("LL_Inject_Manager: Injection complete. " + successCount + " weapons, " + injectionCount + " total injections")
EndFunction

;====================================================================================================================
; EVENTS
;====================================================================================================================

Event OnQuestInit()
	Debug.Trace("LL_Inject_Manager: Quest initialized")
	
	; Small delay to ensure game is fully loaded
	Utility.Wait(2.0)
	
	ProcessAllInjections()
EndEvent