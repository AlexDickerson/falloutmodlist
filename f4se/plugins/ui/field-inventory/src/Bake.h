#pragma once

#include <cstdint>
#include <optional>
#include <string>
#include <vector>

struct Picture
{
	std::vector<std::uint8_t> pixels;  // RGBA
	std::uint32_t             width{ 0 };
	std::uint32_t             height{ 0 };
};

// Colors a texture from a row of a palette, as the game does. The paths start with "textures\". Call it on the
// game's main thread. Nothing if that fails, and the log says why.
std::optional<Picture> BakeColors(const std::string& a_color, const std::string& a_palette, float a_row);

// A texture's picture as it is, with neither side longer than a_largest. Where to call it, and what if it fails: as above.
std::optional<Picture> ReadPicture(const std::string& a_path, std::uint32_t a_largest);
