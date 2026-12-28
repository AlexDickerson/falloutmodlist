#pragma once

#include <array>
#include <bit>
#include <cstdint>
#include <string_view>
#include <utility>

// Which parts of the HUD the player's implant shows: a base set it starts with, and modules found later. Only as
// many of the found modules show as fit in the implant's slots.
namespace Implant
{
	// The modules' bits are stored in saves, so their values stay.
	enum Feature : std::uint32_t
	{
		kCompass = 1u << 0,
		kMarkers = 1u << 1,
		kEnemy = 1u << 2,
		kStealth = 1u << 3,
		kAmmoName = 1u << 4,
		kMagazines = 1u << 5,

		kPrompts = 1u << 16,
		kLoot = 1u << 17,
		kVitals = 1u << 18,
		kAmmo = 1u << 19,
		kMessages = 1u << 20,
	};

	inline constexpr std::uint32_t BASE = kPrompts | kLoot | kVitals | kAmmo | kMessages;
	inline constexpr std::uint32_t MODULES = kCompass | kMarkers | kEnemy | kStealth | kAmmoName | kMagazines;
	inline constexpr std::uint32_t ALL = BASE | MODULES;

	// By the names that the test file uses.
	inline constexpr std::array<std::pair<const char*, Feature>, 6> NAMES{ { { "compass", kCompass }, { "questmarkers", kMarkers },
		{ "enemyhealth", kEnemy }, { "stealth", kStealth }, { "ammotype", kAmmoName }, { "magazines", kMagazines } } };

	struct State
	{
		std::uint32_t found{ 0 };
		std::uint32_t fitted{ 0 };
		bool          operator==(const State&) const = default;
	};

	// Fits a found module if a slot is free.
	inline bool Fit(State& a_state, Feature a_module, int a_slots)
	{
		if (a_state.fitted & a_module) {
			return true;
		}
		if (!(a_state.found & a_module) || std::popcount(a_state.fitted) >= a_slots) {
			return false;
		}
		a_state.fitted |= a_module;
		return true;
	}

	// a_wanted says for a module's name what a test wants: 1 to find and fit it, 0 to take it away, anything else to
	// leave it.
	template <class Wanted>
	State Changed(State a_state, Wanted a_wanted, int a_slots)
	{
		for (const auto& [name, feature] : NAMES) {
			if (const int wanted = a_wanted(name); wanted == 0) {
				a_state.found &= ~static_cast<std::uint32_t>(feature);
				a_state.fitted &= ~static_cast<std::uint32_t>(feature);
			}
		}
		// Removals go first, so that they free their slots.
		for (const auto& [name, feature] : NAMES) {
			if (a_wanted(name) == 1) {
				a_state.found |= feature;
				Fit(a_state, feature, a_slots);
			}
		}
		return a_state;
	}
}
