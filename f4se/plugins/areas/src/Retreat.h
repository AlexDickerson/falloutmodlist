#pragma once

#include "Outline.h"

// Leaving a fight unfinished undoes it: the enemies of that section are back at full health where they started. A section
// where nobody is left stays clear. What the player took stays gone: an enemy that was searched has nothing more to give.
namespace Retreat
{
	void Start(const F4SE::SerializationInterface* a_save);
	void Listen();

	// The player leaves for another area. The enemies are still loaded.
	void LeaveArea(const Outline::Area& a_area);

	// The player left an interior, by a door or for another area.
	void LeaveCell(std::uint32_t a_cell);

	// The game's own timers would refill a cleared place after a week or more.
	void KeepClear();
}
