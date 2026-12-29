#pragma once

// Distant water is drawn without looking through it: no bottom, no depth. So a hard edge shows where an area's cells end.
// Here the nearest pieces of it, 4x4 cells each, are drawn as the game draws the water of a loaded cell.
namespace DistantWater
{
	bool Install();

	bool Toggle();  // for pieces that come into view from now on

	std::string Status();

	// Whether the game takes the camera to be under water. The physics says so, going by a body that follows the camera, but
	// not while the player flies by console command. Distant water is burnt out to white in that state.
	bool IsCameraUnderWater();

	// The guard: "under water" only counts while the camera really is below the surface. Off at the start.
	bool ToggleGuard();
}
