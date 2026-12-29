#pragma once

// The game often loads a texture without its largest levels, and notes how many it left out. Sometimes, mostly with many
// cells loaded at once, that number is 0 although the data starts at a smaller level. The graphics driver then reads past
// the end of the data and crashes. The size of a row tells which level the data really starts at, so the number is
// corrected before the driver gets the texture.
namespace TextureGuard
{
	bool Install();

	std::string Status();
}
