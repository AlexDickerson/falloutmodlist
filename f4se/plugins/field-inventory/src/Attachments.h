#pragma once

#include <cstdint>
#include <optional>
#include <string>
#include <vector>

// Swapping the sights, muzzle, magazine and rail parts of a gun the player carries, without a workbench.
// Main thread only.
namespace Attachments
{
	// The page's answer: every point of this gun that can be changed, and what the player carries for it.
	std::string Describe(RE::PlayerCharacter& a_player, RE::TESObjectWEAP& a_gun, const RE::BGSInventoryItem::Stack& a_stack);

	// The sorted attachments of a stack, which is how the weapon slots know a gun.
	std::vector<std::uint32_t> SortedParts(const RE::ExtraDataList* a_extra);

	// What another part would change about a gun, as [label, text] pairs. For a gun in the inventory, whose lock the caller holds.
	std::string Changes(const RE::TESObjectWEAP& a_gun, const RE::BGSInventoryItem& a_item, std::uint32_t a_stackID, const RE::BGSMod::Attachment::Mod& a_new);

	struct Result
	{
		std::string                               refusal;  // for the player; empty if the part went on
		std::optional<std::vector<std::uint32_t>> parts;    // what the gun has now
	};

	// Puts a part on, or takes off what is there if a_part is 0. a_stack must be in the inventory. It may be gone afterwards.
	Result Fit(RE::PlayerCharacter& a_player, RE::TESObjectWEAP& a_gun, const RE::BGSInventoryItem::Stack& a_stack, std::uint32_t a_point, std::uint32_t a_part);
}
