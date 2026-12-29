#pragma once

// Which switch a recipe falls under. No game types, so the tests can run without the game.

#include <array>
#include <cstddef>
#include <optional>
#include <string_view>

namespace Rule
{
	enum class Made
	{
		kWeaponMod,
		kArmorMod,
		kRobotMod,
		kOtherMod,
		kArmor,
		kWeapon,  // guns and other non-explosive weapons
		kExplosive,
		kAmmo,
		kAid,  // anything eaten, drunk or injected
		kOther
	};

	enum class Switch
	{
		kWeaponMods,
		kArmorMods,
		kRobotMods,
		kChems,
		kFood,
		kAmmo,
		kExplosives,  // grenades and mines
		kMaterials,   // everything else at an item bench
		kSettlement,
		kCount
	};

	struct Info
	{
		const char* key;  // in the INI
		bool        on;   // without an INI
	};

	inline constexpr std::array<Info, static_cast<std::size_t>(Switch::kCount)> SWITCHES{ {
		{ "bWeaponMods", true },
		{ "bArmorMods", true },
		{ "bRobotMods", true },
		{ "bChems", true },
		{ "bFood", true },
		{ "bAmmo", true },
		{ "bExplosives", true },
		{ "bMaterials", true },
		{ "bSettlement", true },
	} };

	// The switch for a recipe, or nothing if it is never touched. bench is the editor ID of the recipe's bench keyword,
	// empty without one.
	inline std::optional<Switch> Sort(Made a_made, std::string_view a_bench)
	{
		// Our own patches take recipes off every bench this way.
		if (a_bench.starts_with("IronMan_")) {
			return std::nullopt;
		}

		switch (a_made) {
		case Made::kWeaponMod:
			return Switch::kWeaponMods;
		case Made::kArmorMod:
			return Switch::kArmorMods;
		case Made::kRobotMod:
			return Switch::kRobotMods;
		case Made::kWeapon:
		case Made::kArmor:
		case Made::kOtherMod:
			return std::nullopt;
		default:
			break;
		}

		// Without a bench, a recipe for armor is what it costs to repair power armor, and a recipe for a list is what
		// scrapping something gives.
		if (a_bench.empty()) {
			return std::nullopt;
		}
		if (a_bench.find("Workshop") != std::string_view::npos) {
			return Switch::kSettlement;
		}
		if (a_bench.find("Cooking") != std::string_view::npos || a_bench.find("Soda") != std::string_view::npos) {
			return Switch::kFood;
		}
		switch (a_made) {
		case Made::kAid:
			return Switch::kChems;
		case Made::kAmmo:
			return Switch::kAmmo;
		case Made::kExplosive:
			return Switch::kExplosives;
		default:
			return Switch::kMaterials;
		}
	}
}
