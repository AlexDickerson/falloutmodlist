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
	check(Sort(Made::kWeapon, "WorkbenchChemlab") == Switch::kExplosives, "grenades");
	check(Sort(Made::kOther, "WorkshopWorkbenchTypePower") == Switch::kSettlement, "settlement");
	check(Rule::SWITCHES[static_cast<std::size_t>(Switch::kWeaponMods)].on, "weapon mods on by default");
	check(!Rule::SWITCHES[static_cast<std::size_t>(Switch::kSettlement)].on, "settlement off by default");
	return failed;
}
