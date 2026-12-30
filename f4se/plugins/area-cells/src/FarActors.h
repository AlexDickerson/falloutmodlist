#pragma once

// With a whole area loaded, everybody in it has a model, four times as many as with the standard grid. Before drawing, the
// game tests every one of them each frame, against each other's lights too, although nobody is seen that far away.
// This hides the models past a distance. The people go on living, and they can still be hit.
namespace FarActors
{
	// On the thread of the main loop, once a frame. a_on: an area is loaded.
	void Frame(bool a_on);

	// Returns the next distance in game units, 0 for off.
	float NextDistance();

	std::string Status();
}
