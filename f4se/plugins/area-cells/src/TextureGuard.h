#pragma once

// Three crashes at Beacon Hill 6,1 and one without this plugin: the graphics driver reads past the end of the data that
// the game gives it for a new texture. Here every size is checked first. A texture with missing data gets black in its
// place, and the log says enough about it to find its file.
namespace TextureGuard
{
	bool Install();

	std::string Status();
}
