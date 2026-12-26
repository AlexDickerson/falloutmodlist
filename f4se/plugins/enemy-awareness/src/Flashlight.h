#pragma once

// The player's flashlight gives them away. The game lets a Pip-Boy light shine on the player, but a flashlight only shines
// ahead, so to the game someone behind one stands in the dark.
namespace Flashlight
{
	struct Settings
	{
		bool bright{ true };   // whoever looks for the player sees them as if in bright light
		bool noticed{ true };  // whoever the light falls on turns around, even with their back to it
	};

	// Once, at startup. Whatever isn't laid out as expected is left alone.
	void Install();

	void Set(const Settings& a_settings);

	// Once per frame, on the main thread.
	void Update(RE::PlayerCharacter& a_player, float a_now);
}
