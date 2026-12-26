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
		bool  now{ false };    // don't wait for the game's next update
		bool  direct{ false };  // walk straight there, not from cover to cover
	};

	// Replaces all earlier orders. Enemies without one get their usual area back.
	void Set(const std::unordered_map<Awareness::Key, Area>& a_orders);

	// Those who broke off a walk to an earlier place since the last call.
	std::vector<Awareness::Key> TakeTurned();

	// Whether the game has taken over the enemy's latest order. Until then the enemy can't follow it.
	bool IsTaken(Awareness::Key a_enemy);

	// Changes an enemy's area without waiting for the game, if the order says so or has been lying for a moment.
	// In the middle of some fights the game also switches an enemy's area off, and then it ignores all orders. This switches
	// it on again. That happens when the enemy finds no path to its place, so it needs another one.
	enum class Pressed
	{
		kNothing,
		kLate,  // the order had been lying
		kOff    // the area was off
	};
	// Call it on the main thread, with the enemy's combat controller.
	Pressed Press(void* a_controller);

	// What the enemy's combat AI is doing, by the names of its running behaviors, for the log. Nothing if the enemy can't
	// be asked now. Main thread only.
	std::optional<std::string> Doing(RE::Actor& a_enemy);

	// How the paths of the enemy's walks to its area went since then, for the log.
	std::string WalkSince(Awareness::Key a_enemy, float a_since);

	// What the game says about an enemy's areas, for the log.
	std::string Describe(void* a_controller);
}
