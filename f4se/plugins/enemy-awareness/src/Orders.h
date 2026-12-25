#pragma once

#include "Awareness.h"

// Sends single enemies to a place, by way of the area that the game's combat AI keeps each enemy in. An enemy outside
// its area walks back to the middle of it, and inside it fights as usual.
namespace Orders
{
	// Once, at startup.
	void Install();

	struct Area
	{
		Point place;
		float radius{ 0.0f };  // game units
	};

	// Replaces all earlier orders. Enemies without one get their usual area back.
	void Set(const std::unordered_map<Awareness::Key, Area>& a_orders);

	// Whether the game has taken over the enemy's latest order. Some enemies never do: those told to hold a position or
	// to stay near something have another kind of area.
	bool IsTaken(Awareness::Key a_enemy);

	// In the middle of some fights the game stops updating an enemy's area, and the last one stays in force. This changes
	// the area without waiting for the game, if it has let an order or the end of one lie for a moment. True if it did.
	// Call it on the main thread, with the enemy's combat controller.
	bool Press(void* a_controller);

	// What the game says about an enemy's areas, for the log.
	std::string Describe(void* a_controller);
}
