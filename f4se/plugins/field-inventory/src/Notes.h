#pragma once

#include <string>

// The player's holotapes and paper notes, for the Notes page.
namespace Notes
{
	// [{"id","name","kind":"audio"|"screen"|"note","playing","text"}], holotapes first, each by name. A "screen"
	// holotape is a game or a terminal, which only the Pip-Boy can run.
	std::string List(RE::PlayerCharacter& a_player);

	// Plays a holotape that the player has, or stops it if it plays.
	void Toggle(RE::PlayerCharacter& a_player, std::uint32_t a_id);
}
