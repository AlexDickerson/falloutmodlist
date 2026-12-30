#pragma once

// With a whole area loaded, everybody in it has a model, four times as many as with the standard grid. Before drawing, the
// game tests every one of them each frame, against each other's lights too, although nobody is seen that far away.
// This hides the models past a distance. The people go on living, and they can still be hit.
namespace FarActors
{
	// On the thread of the main loop, once a frame. a_on: an area is loaded.
	void Frame(bool a_on);

	// Hide past 10240 units, past 6144, compare, off. Comparing takes everybody drawn and both distances in turn, 2 s each,
	// and writes the lengths of the frames to the log every 24 s. Returns what it does now.
	std::string Next();

	std::string Status();
}
