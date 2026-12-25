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
}
