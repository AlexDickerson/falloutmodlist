#include "Slots.h"

#include <cstdio>

int SlotsTests()
{
	using namespace Slots;

	int        failures = 0;
	const auto check = [&](bool a_ok, const char* a_what) {
		if (!a_ok) {
			std::printf("FAILED: %s\n", a_what);
			++failures;
		}
	};

	const Weapon ak{ 1, { 10, 11 } }, akShort{ 1, { 10, 12 } }, g3{ 2, {} }, glock{ 3, {} }, colt{ 4, {} };
	Loadout      loadout;

	check(loadout.Use(ak, Kind::kPrimary, true) == Answer::kCombat, "nothing new in combat, not even with a free slot");
	check(!loadout.slots[0], "a refused weapon gets no slot");
	check(loadout.Use(ak, Kind::kPrimary, false) == Answer::kInSlot && loadout.slots[0] == ak, "first gun, first slot");
	check(loadout.Use(ak, Kind::kPrimary, false) == Answer::kInSlot && !loadout.slots[1], "the same gun takes one slot");
	check(loadout.Use(akShort, Kind::kPrimary, false) == Answer::kInSlot && loadout.slots[1] == akShort, "other attachments, other weapon");
	check(loadout.Use(g3, Kind::kPrimary, false) == Answer::kFull, "third primary");
	check(loadout.Use(glock, Kind::kSidearm, false) == Answer::kInSlot && loadout.slots[2] == glock, "sidearm");
	check(loadout.Use(colt, Kind::kSidearm, false) == Answer::kFull, "second sidearm");
	check(loadout.Use(akShort, Kind::kPrimary, true) == Answer::kInSlot, "slotted guns work in combat");

	// A successful inner check can still be vetoed by the next hook.
	for (bool full : { false, true }) {
		for (bool panel : { false, true }) {
			Loadout live = full ? loadout : Loadout{};
			const auto before = live.slots;
			const auto result = CheckEquip(live, g3, Kind::kPrimary, false, panel);
			check(result == (full && !panel ? Answer::kFull : Answer::kInSlot), "only the panel may replace");
			check(live.slots == before, "an outer veto leaves all slots unchanged for saving");
		}
	}
	check(CheckEquip(loadout, g3, Kind::kPrimary, true, true) == Answer::kCombat, "panel cannot replace in combat");

	loadout.Replace(g3, Kind::kPrimary, akShort);
	check(loadout.slots[0] == ak && loadout.slots[1] == g3, "the gun in hand gives way");
	loadout.Replace(akShort, Kind::kPrimary, glock);
	check(loadout.slots[0] == akShort && loadout.slots[1] == g3 && loadout.slots[2] == glock, "otherwise the first slot does");

	check(loadout.Put(1, akShort, Kind::kPrimary) && loadout.slots[0] == g3 && loadout.slots[1] == akShort, "primaries trade places");
	check(loadout.Put(0, ak, Kind::kPrimary) && loadout.slots[0] == ak && !loadout.Find(g3), "a new gun replaces the old one");
	check(!loadout.Put(2, g3, Kind::kPrimary) && loadout.slots[2] == glock, "wrong kind of slot");
	check(!loadout.Put(COUNT, g3, Kind::kPrimary), "no such slot");

	check(KINDS[KEYED[0]] == Kind::kSidearm && KEYED[1] == 0 && KEYED[2] == 1 && KINDS[KEYED[3]] == Kind::kMelee, "keys: sidearm, primaries, melee");
	check(KeyCode(1) == '1' && KeyCode(4) == '4' && KeyCode(10) == '0' && KeyCode(28) == 0xA4, "keys in the order of the dropdown");
	check(KeyCode(0) == 0 && KeyCode(-1) == 0 && KeyCode(29) == 0, "no key");

	check(PanelReason(nullptr, "rig", "generic") == "rig", "Field Inventory wraps Rig, copy before Rig consumes its text");
	check(PanelReason(nullptr, nullptr, "rig") == "rig", "Rig wraps Field Inventory, message already replaced");
	check(PanelReason("slots", nullptr, "generic") == "slots", "slot refusal");
	check(PanelReason(nullptr, nullptr, "game") == "game", "ordinary message");
	check(PanelReason(nullptr, nullptr, nullptr).empty(), "missing message");

	const auto line = ParseLine("dak4570pistol.esp:0000aB  Comanche");
	check(line && line->first == "dak4570pistol.esp" && line->second == 0xAB, "list line");
	check(!ParseLine("; note: 123456") && !ParseLine("") && !ParseLine("a.esp:12") && !ParseLine("a.esp:00zz00 x"), "not list lines");
	return failures;
}
