#pragma once

#include <algorithm>
#include <string_view>

// Tells which animations hold a gun at the eye. Knows nothing about the game, so it can be tested without it.
namespace Sights
{
	inline bool SameText(std::string_view a_left, std::string_view a_right)
	{
		constexpr auto lower = [](char a_char) { return a_char >= 'A' && a_char <= 'Z' ? static_cast<char>(a_char + 32) : a_char; };
		return std::ranges::equal(a_left, a_right, {}, lower, lower);
	}

	// The game's clips are called Animations\44Pistol\WPNIdleSighted.hkt for every gun. Which file that is depends on the gun.
	inline bool IsAimedIdle(std::string_view a_animation)
	{
		const auto file = a_animation.substr(a_animation.find_last_of("\\/") + 1);  // the whole text if there is none
		return SameText(file.substr(0, file.find('.')), "WPNIdleSighted");
	}

	// Only the player has a first person body, on foot and in power armor.
	inline bool IsFirstPerson(std::string_view a_rootGraph)
	{
		return SameText(a_rootGraph, "RootBehavior.hkb") || SameText(a_rootGraph, "PowerArmorFirstRoot.hkb");
	}
}
