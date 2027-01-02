#pragma once

#include <algorithm>
#include <cstdint>
#include <format>
#include <string>
#include <vector>

namespace CardValues
{
	struct Row
	{
		std::string label;
		std::string value;
	};

	// The game groups all "$dr" rows of a card under one label, with an icon for each damage type. Poison and radiation
	// don't follow the armor rule, so they get a row of their own. The numbers are the game's, as in the table that
	// AddItemCardInfoEntry's callers read: physical 1, poison 2, fire 3, energy and electric 4, cold 5, radiation 6.
	inline const char* ResistanceLabel(std::uint32_t a_damageType)
	{
		switch (a_damageType) {
		case 2:
			return "Poison Resist";
		case 6:
			return "Rad Resist";
		default:
			return nullptr;
		}
	}

	template <class T>
	inline T Energy(T total, float electric)
	{
		return std::max(total - electric, T{});
	}

	inline double Difference(double difference, float electric, float worn)
	{
		return difference - (electric - worn);
	}

	inline float Displayed(float shown, float actual, float assumed)
	{
		return assumed > 0.0f ? shown * (actual / assumed) : shown;
	}

	inline void WeaponRows(std::vector<Row>& rows, float strength, int noise, float a_electric)
	{
		if (strength > 0.0f) {
			rows.push_back({ "Strength", std::format("{:g}", strength) });
		}
		if (noise >= 0) {
			rows.push_back({ "Noise", std::format("{}", noise) });
		}
		if (a_electric > 0.0f) {
			// Kept in the game's own damage too, because FallUI's lists add that up.
			rows.push_back({ "Electric part", std::format("{:g}", a_electric) });
		}
	}

	inline void ArmorRows(std::vector<Row>& rows, float endurance, bool fullSet, float a_electric)
	{
		if (endurance > 0.0f) {
			// In the label, because the value's field has room for about five letters.
			rows.push_back({ fullSet ? "Endurance (full set)" : "Endurance", std::format("{:g}", endurance) });
		}
		if (a_electric > 0.0f) {
			rows.push_back({ "Electric Threshold", std::format("{:g}", a_electric) });
		}
	}

	inline void AmmoDamage(std::vector<Row>& rows, float damage)
	{
		if (damage > 0.0f) {
			rows.push_back({ "Damage", std::format("{:g}", damage) });
		}
	}
}
