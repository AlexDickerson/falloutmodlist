#pragma once

// Distant water is drawn without looking through it: no bottom, no depth. So a hard edge shows where an area's cells end.
// Here the nearest pieces of it, 4x4 cells each, are drawn as the game draws the water of a loaded cell.
namespace DistantWater
{
	bool Install();

	bool Toggle();  // for pieces that come into view from now on

	std::string Status();

	// Whether the game takes the camera to be under water. Only touching water and loading screens change that, so it
	// stays on when a command lifts the player out, and distant water is then burnt out to white.
	bool IsCameraUnderWater();
	void SetCameraDry();
}
