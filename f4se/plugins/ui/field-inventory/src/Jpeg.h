#pragma once

#include "Bake.h"

// The picture as a JPEG file, drawn in shades of one color like everything on the Pip-Boy. Empty if Windows can't.
std::vector<std::uint8_t> WriteJpeg(const Picture& a_picture, std::uint8_t a_red, std::uint8_t a_green, std::uint8_t a_blue);
