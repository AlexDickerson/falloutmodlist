#pragma once

#include <string>

// Measures whether the tasks that plugins hand to F4SE can run while the game updates the player. If they can, a task
// that changes the game races against that update.
namespace Threads
{
	// Call around the player's update.
	void UpdateBegins();
	void UpdateEnds();

	// Sends tasks for a_seconds and returns what happened, as JSON. Call from a thread of our own.
	std::string Measure(double a_seconds);
}
