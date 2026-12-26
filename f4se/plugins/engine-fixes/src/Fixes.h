#pragma once

// Each returns whether the game's code looked as expected and is changed now.

namespace Fixes
{
	// When the plugin loads.
	bool LockpickAngle();
	bool CraftingHighlight();
	bool PreviewHighlight();
	bool CreationClub();
	bool MessageOfTheDay();
	bool SilentPlayer();
	bool StrayHits();
	bool CompanionCollision();
	bool Greetings();
	bool ReloadAndView();
	bool CompanionCarryWeight();
	bool PipboyMusic();

	// When the game has loaded its plugins.
	bool InteriorFog();
	bool OutlineHighlight();
	bool GreetingDistance();
	bool PipboyMusicStations();

	// After a saved game has loaded.
	void LeavePipboyMusic();
}
