#pragma once

#include "Outline.h"

// Hides distant buildings, so that an area doesn't show how close the next one is. The land and its trees stay.
//
// The game draws what is beyond the loaded cells from ready-made blocks: land, objects and trees each hang under a node
// of their own. An object block holds everything built on 4 x 4 cells (16,384 units) or more.
namespace Distance
{
	// Call it again and again while the player is in the area: the game loads and swaps blocks as the player moves.
	void Hide(const Outline::Area& a_area, bool a_keepTrees);

	// Shows again what Hide has hidden.
	void ShowAll();
}
