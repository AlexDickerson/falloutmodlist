#pragma once

// The second choice next to the game's own prompt: equip, eat, take, trade.
namespace Prompts
{
	bool Install();        // once the game's data is loaded
	void ReadSettings();
	void Forget();         // before a save is loaded
	void GivePerks(RE::PlayerCharacter& a_player);
	void Update(RE::PlayerCharacter& a_player);  // each frame that the game isn't paused
}
