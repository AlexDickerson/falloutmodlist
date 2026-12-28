#pragma once

#include "Gear.h"

#include <string>

namespace Worn
{
	// What the player's gear gives, with a line in the log each time it changes. Call it on the player's own update.
	inline std::uint32_t Features(const RE::PlayerCharacter& a_player, const Gear::Rules& a_rules)
	{
		constexpr std::uint32_t SLOTS = 32;

		if (RE::PowerArmor::ActorInPowerArmor(a_player)) {
			return Gear::kAll;
		}
		std::uint32_t features = a_rules.bare;
		std::string   items;
		if (const auto biped = a_player.biped) {  // keeps it alive while we read
			const RE::TESForm* last = nullptr;
			for (std::uint32_t slot = 0; slot < SLOTS; ++slot) {
				const auto* const item = biped->object[slot].parent.object;
				// One piece can fill several slots, which are next to each other often enough to skip the repeat.
				if (!item || item == last || !item->Is(RE::ENUM_FORM_ID::kARMO)) {
					continue;
				}
				last = item;
				const std::string name{ RE::TESFullName::GetFullName(*item) };
				if (const auto gives = Gear::Gives(a_rules, name)) {
					features |= gives;
					items += "[" + name + "]";
				}
			}
		}
		static std::string before{ "?" };
		if (items != before) {
			before = items;
			REX::INFO("worn gear for the HUD: {} (features {})", items.empty() ? "none" : items, features);
		}
		return features;
	}
}
