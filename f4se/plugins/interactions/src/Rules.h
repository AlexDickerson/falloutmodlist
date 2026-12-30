#pragma once

// What a prompt is for and what breaks. No game types, so the tests cover it.

#include <algorithm>
#include <cstdint>
#include <string>
#include <string_view>

namespace Rules
{
	// The entries of the perk in IronManInteractions.esp, by their number there. See tools/interactions/build.py.
	enum class Prompt : std::uint16_t
	{
		kEquip,     // a weapon or armor lying around
		kEat,       // food, also on a plant
		kDrink,     // drinks
		kUse,       // chems and other aid
		kTake,      // a book or note, without reading it
		kFromList,  // the selected row of a container or body
		kTrade,
		kInventory,
		kTotal
	};

	enum class Aid
	{
		kFood,
		kDrink,
		kOther
	};

	constexpr Aid KindOfAid(bool a_food, bool a_drink) { return a_drink ? Aid::kDrink : a_food ? Aid::kFood : Aid::kOther; }

	constexpr Prompt PromptFor(Aid a_aid)
	{
		return a_aid == Aid::kFood ? Prompt::kEat : a_aid == Aid::kDrink ? Prompt::kDrink : Prompt::kUse;
	}

	enum class Breaks
	{
		kNot,
		kGlass,
		kCeramic,
		kOil,
		kCryo,
		kRadio
	};

	// Junk made of nothing but glass and ceramic. A camera has a lens and doesn't shatter.
	constexpr Breaks Junk(bool a_glass, bool a_ceramic, bool a_other)
	{
		return a_other ? Breaks::kNot : a_glass ? Breaks::kGlass : a_ceramic ? Breaks::kCeramic : Breaks::kNot;
	}

	// Drinks have no components, but their models say what they come in.
	inline bool IsBottle(std::string_view a_model)
	{
		std::string lower(a_model);
		std::ranges::transform(lower, lower.begin(), [](char c) { return c >= 'A' && c <= 'Z' ? static_cast<char>(c + 32) : c; });
		return lower.contains("bottle") && !lower.contains("whistle");
	}

	// The game keeps one noise per person. The crash of a bottle must not hide the louder shot that broke it.
	constexpr bool IsHeard(int a_crash, int a_shot) { return a_crash > a_shot; }
}
