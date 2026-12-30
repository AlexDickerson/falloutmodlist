#pragma once

// Glass and ceramics shatter when they are hit, fuel blows up, and a laser switches radios.
namespace Breaking
{
	bool Install();  // once the game's data is loaded
	void ReadSettings();
	void Forget();   // before a save is loaded
	void Update(RE::PlayerCharacter& a_player);  // each frame that the game isn't paused
}
