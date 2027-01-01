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
	bool ScopeZoom();
	bool ZoomSensitivity();
	bool WetMaterialCrash();
	bool GunView();
	bool LateReloadComplete();
	bool EarlyReloadEnd();
	bool LastShellCount();
	bool AnimationSets();
	bool TextureUploads();
	bool LowerGun();

	// After all F4SE plugins have loaded.
	bool OutfitRedress();

	// When the game has loaded its plugins.
	void ProneView();
	bool InteriorFog();
	bool OutlineHighlight();
	bool GreetingDistance();
	bool PipboyMusicStations();
	bool StationsOnAir();
	bool RimLight();
	bool WorkshopHighlight();
	bool HidePipboy();
	bool ZoomSensitivityScopes();
	bool LeftoverBench();

	// After a saved game has loaded.
	void LeavePipboyMusic();
	void KeepStationsOnAir();
	void FreeSavedBenchLock();

	// After every load: a save brings its own field of view.
	void SetGunView();
}
