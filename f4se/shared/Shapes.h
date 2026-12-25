#pragma once

#include <array>
#include <vector>

// Shapes to draw on the HUD, in pixels of its 1280 by 720 stage. Knows nothing about the game, so what
// makes shapes can be tested without it.
namespace Shapes
{
	using Point = std::array<double, 2>;
	using Contour = std::vector<Point>;

	struct Shape
	{
		std::vector<Contour> contours;  // filled together, so that a contour inside another one is a hole
		double               alpha{ 1.0 };
	};
}
