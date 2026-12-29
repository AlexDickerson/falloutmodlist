#pragma once

#include <algorithm>
#include <array>
#include <cstdint>
#include <string_view>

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

	struct Module
	{
		const char*   name;   // in the test file
		std::uint32_t gives;  // one or more features
		const char*   title;  // on the rig page
		const char*   what;
	};

	// What the player finds and fits. A line for each, so splitting or joining them is a change here alone: saves
	// keep the features' bits.
	inline constexpr std::array<Module, 4> LIST{ {
		{ "navigation", kCompass | kMarkers, "Navigation", "Compass and quest markers" },
		{ "threat", kEnemy, "Threat", "Enemy health" },
		{ "stealth", kStealth, "Stealth", "Hidden or seen" },
		{ "ammunition", kAmmoName | kMagazines, "Ammunition", "Ammo type and magazines" },
	} };

	// How many slots are in use.
	inline int Used(std::uint32_t a_fitted)
	{
		return static_cast<int>(std::ranges::count_if(LIST, [&](const Module& a_module) { return (a_fitted & a_module.gives) != 0; }));
	}

	struct State
	{
		std::uint32_t found{ 0 };
		std::uint32_t fitted{ 0 };
		bool          operator==(const State&) const = default;
	};

	// Fits a found module if a slot is free.
	inline bool Fit(State& a_state, const Module& a_module, int a_slots)
	{
		if (a_state.fitted & a_module.gives) {
			a_state.fitted |= a_module.gives;  // a save from before a join can hold only a part
			return true;
		}
		if (!(a_state.found & a_module.gives) || Used(a_state.fitted) >= a_slots) {
			return false;
		}
		a_state.fitted |= a_module.gives;
		return true;
	}

	// a_wanted says for a module's name what a test wants: 1 to find and fit it, 0 to take it away, anything else to
	// leave it.
	template <class Wanted>
	State Changed(State a_state, Wanted a_wanted, int a_slots)
	{
		for (const auto& module : LIST) {
			if (a_wanted(module.name) == 0) {
				a_state.found &= ~module.gives;
				a_state.fitted &= ~module.gives;
			}
		}
		// Removals go first, so that they free their slots.
		for (const auto& module : LIST) {
			if (a_wanted(module.name) == 1) {
				a_state.found |= module.gives;
				Fit(a_state, module, a_slots);
			}
		}
		return a_state;
	}

	// Takes one module out and fits another, by their places in LIST counted from 1, 0 for none. Nothing changes if
	// the new one can't go in.
	inline bool Swap(State& a_state, int a_out, int a_in, int a_slots)
	{
		const auto valid = [](int a_id) { return a_id >= 0 && a_id <= static_cast<int>(LIST.size()); };
		if (!valid(a_out) || !valid(a_in) || (!a_out && !a_in)) {
			return false;
		}
		State next = a_state;
		if (a_out) {
			next.fitted &= ~LIST[a_out - 1].gives;
		}
		if (a_in && !Fit(next, LIST[a_in - 1], a_slots)) {
			return false;
		}
		a_state = next;
		return true;
	}
}
