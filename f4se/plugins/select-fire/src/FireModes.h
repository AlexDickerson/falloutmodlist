#pragma once

#include <Shapes.h>

#include <cmath>
#include <numbers>

// The fire selector on the ammo counter. Knows nothing about the game, so it is tested without it.
namespace FireModes
{
	enum class Mode
	{
		kFixed,  // no gun, or one with a single mode: there is nothing to select
		kSemiAuto,
		kFullAuto,
	};

	// The rounds in the gun are a text field of 52 by 46. The selector ends just left of it and stays
	// between these heights, which keeps it above the line under the number.
	inline constexpr double RIGHT{ -5.0 };
	inline constexpr double TOP{ 6.0 };
	inline constexpr double BOTTOM{ 36.0 };

	inline constexpr double DIMMED{ 0.4 };  // the mark that isn't selected

	// The lever as seen from the side of the gun: a round hub with a screw hole, narrowing to a rounded tip.
	// a_angle is in radians, clockwise from the right as y points down.
	inline Shapes::Shape Lever(double a_angle)
	{
		constexpr double        PI{ std::numbers::pi };
		constexpr Shapes::Point HUB{ -12.0, 21.0 };
		constexpr double        HUB_RADIUS{ 5.5 };
		constexpr double        TIP_RADIUS{ 1.8 };
		constexpr double        HOLE_RADIUS{ 2.0 };
		constexpr double        LENGTH{ 13.0 };  // from the middle of the hub to the middle of the tip
		constexpr int           STEPS{ 16 };

		const Shapes::Point tip{ HUB[0] + LENGTH * std::cos(a_angle), HUB[1] + LENGTH * std::sin(a_angle) };
		const auto          arc = [](Shapes::Contour& a_out, const Shapes::Point& a_middle, double a_radius, double a_from, double a_to) {
			for (int i = 0; i <= STEPS; ++i) {
				const double angle = a_from + (a_to - a_from) * i / STEPS;
				a_out.push_back({ a_middle[0] + a_radius * std::cos(angle), a_middle[1] + a_radius * std::sin(angle) });
			}
		};

		// The straight sides touch both circles at this angle from the lever's direction.
		const double    side = std::acos((HUB_RADIUS - TIP_RADIUS) / LENGTH);
		Shapes::Contour body;
		arc(body, HUB, HUB_RADIUS, a_angle + side, a_angle + 2.0 * PI - side);
		arc(body, tip, TIP_RADIUS, a_angle - side, a_angle + side);
		body.push_back(body.front());
		Shapes::Contour hole;
		arc(hole, HUB, HOLE_RADIUS, 0.0, 2.0 * PI);
		return { { body, hole } };
	}

	// A bullet with its tip up.
	inline Shapes::Contour Bullet(double a_left, double a_top)
	{
		constexpr double WIDTH{ 4.4 };
		constexpr double HEIGHT{ 11.0 };
		const auto       at = [&](double a_x, double a_y) { return Shapes::Point{ a_left + WIDTH * a_x, a_top + HEIGHT * a_y }; };
		return { at(0.5, 0.0), at(0.8, 0.18), at(1.0, 0.42), at(1.0, 1.0), at(0.0, 1.0), at(0.0, 0.42), at(0.2, 0.18), at(0.5, 0.0) };
	}

	// The lever points up at one bullet for semi-auto, or down at three for full auto.
	inline std::vector<Shapes::Shape> Draw(Mode a_mode)
	{
		if (a_mode == Mode::kFixed) {
			return {};
		}
		constexpr double LEFT{ -33.4 };  // of the bullets next to the lever
		constexpr double PITCH{ 6.2 };
		constexpr double SEMI_TOP{ 7.0 };
		constexpr double FULL_TOP{ 24.0 };
		constexpr double SWING{ 38.0 * std::numbers::pi / 180.0 };

		const bool full = a_mode == Mode::kFullAuto;
		return {
			Lever(std::numbers::pi + (full ? -SWING : SWING)),
			{ { Bullet(LEFT, SEMI_TOP) }, full ? DIMMED : 1.0 },
			{ { Bullet(LEFT, FULL_TOP), Bullet(LEFT - PITCH, FULL_TOP), Bullet(LEFT - 2.0 * PITCH, FULL_TOP) }, full ? 1.0 : DIMMED },
		};
	}
}
