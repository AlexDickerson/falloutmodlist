#pragma once

#include <Shapes.h>

#include <algorithm>

// The fire modes of a gun and their icons on the ammo counter. Knows nothing about the game, so it is
// tested without it.
namespace FireModes
{
	struct Modes
	{
		bool semi{ false };
		bool full{ false };
		bool fullSelected{ false };

		bool operator==(const Modes&) const = default;
	};

	// The rounds in the gun are a text field of 52 by 46. The icons end just left of it, as high as its digits.
	inline constexpr double RIGHT{ -5.0 };
	inline constexpr double TOP{ 9.0 };
	inline constexpr double HEIGHT{ 24.0 };

	inline constexpr double WIDTH{ 6.0 };   // of one cartridge
	inline constexpr double PITCH{ 8.0 };   // between the cartridges of one mode
	inline constexpr double GAP{ 7.0 };     // between the modes
	inline constexpr double LINE{ 1.0 };    // thickness of an outline
	inline constexpr int    FULL_AUTO{ 3 };  // cartridges in the icon

	// A cartridge standing on its base: a straight case, a shoulder and a pointed bullet.
	inline Shapes::Contour Cartridge(double a_x, double a_inset)
	{
		// Half the width, and the height it is reached at, both as shares.
		constexpr Shapes::Point SIDE[]{ { 0.12, 0.0 }, { 0.38, 0.12 }, { 0.62, 0.30 }, { 0.62, 0.40 }, { 1.0, 0.50 }, { 1.0, 1.0 } };

		const double    middle = a_x + WIDTH / 2.0;
		const double    top = TOP + a_inset * 2.0;  // the tip is narrow, so its outline needs more room
		const double    bottom = TOP + HEIGHT - a_inset;
		Shapes::Contour points;
		const auto      add = [&](const Shapes::Point& a_point, double a_side) {
			const double half = std::max(0.0, a_point[0] * WIDTH / 2.0 - a_inset);
			points.push_back({ middle + a_side * half, top + (bottom - top) * a_point[1] });
		};
		for (const auto& point : SIDE) {
			add(point, 1.0);
		}
		for (auto point = std::rbegin(SIDE); point != std::rend(SIDE); ++point) {
			add(*point, -1.0);
		}
		points.push_back(points.front());
		return points;
	}

	// One cartridge for semi-auto and three for full auto. The selected mode is solid, the other an outline.
	// A gun with one mode has only that icon.
	inline std::vector<Shapes::Shape> Draw(const Modes& a_modes)
	{
		std::vector<Shapes::Shape> shapes;
		double                     right = RIGHT;
		const auto                 add = [&](int a_cartridges, bool a_selected) {
			const double left = right - WIDTH - PITCH * (a_cartridges - 1);
			for (int i = 0; i < a_cartridges; ++i) {
				const double  x = left + PITCH * i;
				Shapes::Shape shape{ Cartridge(x, 0.0) };
				if (!a_selected) {
					shape.push_back(Cartridge(x, LINE));
				}
				shapes.push_back(std::move(shape));
			}
			right = left - GAP;
		};
		if (a_modes.full) {
			add(FULL_AUTO, a_modes.fullSelected);
		}
		if (a_modes.semi) {
			add(1, !a_modes.fullSelected);
		}
		return shapes;
	}
}
