#include "Rule.h"

#include <cstdio>

int main()
{
	using Rule::Made;
	using Rule::Sort;
	using Rule::Switch;

	int        failed = 0;
	const auto check = [&](bool a_ok, const char* a_what) {
		if (!a_ok) {
			std::printf("FAILED: %s\n", a_what);
			++failed;
		}
	};

	check(Sort(Made::kWeaponMod, "") == Switch::kWeaponMods, "weapon mods have no bench keyword");
	check(Sort(Made::kArmorMod, "") == Switch::kArmorMods, "armor mods");
	check(!Sort(Made::kArmor, ""), "power armor repair is never touched");
	check(!Sort(Made::kArmor, "WorkbenchArmor"), "armor stays uncraftable");
	check(!Sort(Made::kArmor, "IronMan_NoWorkbench"), "switched off armor");
	check(!Sort(Made::kWeapon, "IronMan_NoWorkbench_Gear"), "switched off by another of our patches");
	check(!Sort(Made::kOther, ""), "scrap yields are never touched");
	check(Sort(Made::kAid, "WorkbenchChemlab") == Switch::kChems, "chems");
	check(Sort(Made::kAid, "DLC04_WorkbenchSoda") == Switch::kFood, "drinks");
	check(Sort(Made::kAid, "WorkbenchCooking") == Switch::kFood, "food");
	check(Sort(Made::kAmmo, "WorkbenchChemlab") == Switch::kAmmo, "ammo");
	check(Sort(Made::kExplosive, "WorkbenchChemlab") == Switch::kExplosives, "grenades and mines");
	check(!Sort(Made::kExplosive, "IronMan_NoWorkbench"), "disabled explosive");
	check(!Sort(Made::kWeapon, "WorkbenchChemlab"), "a gun conversion keeps its perk and ingredients");
	check(!Sort(Made::kWeapon, "WorkshopWorkbenchTypePower"), "workshop gun");
	check(!Sort(Made::kWeapon, "WorkbenchCooking"), "cooking bench gun");
	check(!Sort(Made::kArmor, "WorkshopWorkbenchTypePower"), "workshop armor");
	check(Sort(Made::kOther, "WorkshopWorkbenchTypePower") == Switch::kSettlement, "settlement");
	check(Rule::SWITCHES[static_cast<std::size_t>(Switch::kWeaponMods)].on, "weapon mods on by default");
	check(Rule::SWITCHES[static_cast<std::size_t>(Switch::kSettlement)].on, "settlement on by default");
	using Rule::Test;
	struct Item
	{
		Test test;
		struct
		{
			bool compareOr;
		} data;
		Item* next;
	};
	const auto classify = [](const Item& a_item) { return a_item.test; };
	Item after{ Test::kOther, { false }, nullptr };
	Item perk{ Test::kSelfPerkOne, { false }, &after };
	Item global{ Test::kGlobalOne, { true }, &perk };
	Item before{ Test::kOther, { false }, &global };
	auto* head = &before;
	check(Rule::RemovePerks(head, classify) == 1 && head == &before && before.next == &after,
		"a free perk satisfies the entire global OR perk pair and keeps both neighbors");
	head = &global;
	check(Rule::RemovePerks(head, classify) == 1 && head == &after, "pair at the head");

	before.next = &global;
	before.data.compareOr = true;
	head = &before;
	check(Rule::RemovePerks(head, classify) == 0 && before.next == &global && global.next == &perk,
		"keep a longer OR chain intact");
	global.data.compareOr = false;
	head = &global;
	check(Rule::RemovePerks(head, classify) == 1 && head == &global && global.next == &after,
		"a separate global gate stays");
	global.next = &perk;
	global.data.compareOr = true;
	perk.test = Test::kOther;
	check(Rule::RemovePerks(head, classify) == 0 && global.next == &perk, "keep an unrelated OR");
	perk.test = Test::kRequiredPerk;
	check(Rule::RemovePerks(head, classify) == 0 && global.next == &perk, "keep an unobserved perk OR form");
	head = &perk;
	check(Rule::RemovePerks(head, classify) == 1 && head == &after, "existing standalone perk requirement");
	perk.test = Test::kSelfPerkOne;
	perk.data.compareOr = true;
	perk.next = nullptr;
	head = &global;
	check(Rule::RemovePerks(head, classify) == 0 && head == &global, "keep a dangling OR");
	perk.data.compareOr = false;
	check(Rule::RemovePerks(head, classify) == 1 && !head, "pair is the entire condition list");
	return failed;
}
