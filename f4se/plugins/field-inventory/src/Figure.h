#pragma once

#include <span>
#include <string>

// The model files of something that stands upright: armor on a body, a power armor or a robot. Each answer is the
// fields "models" and "swaps", as Items.h writes them for an item. Main thread only.
namespace Figure
{
	// A piece of armor as it is made. The instance data decides which of its looks it has.
	struct Piece
	{
		const RE::TESObjectARMO*    armor;
		const RE::TBO_InstanceData* instance;
		const RE::ExtraDataList*    extra{ nullptr };  // holds its mods. Only power armor needs it
	};

	// Armor on the player's body and head, with their own outfit under single pieces. Hold the inventory's lock.
	std::string Person(RE::PlayerCharacter& a_player, const Piece& a_piece);

	// All pieces on the bare frame.
	std::string PowerArmor(std::span<const Piece> a_pieces);

	// The parts a robot is built of.
	std::string Robot(const RE::BGSObjectInstanceExtra& a_parts);
}
