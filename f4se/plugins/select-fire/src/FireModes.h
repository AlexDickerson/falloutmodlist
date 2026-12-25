#pragma once

#include "Burst.h"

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
		kBurst,
		kFullAuto,
	};

	// What the selector shows for the gun in hand.
	struct Selector
	{
		Mode mode{ Mode::kFixed };
		bool burst{ false };
		bool fullAuto{ true };

		bool operator==(const Selector&) const = default;
	};

	// The order in which the key goes through the modes.
	inline Mode Next(const Selector& a_now)
	{
		switch (a_now.mode) {
		case Mode::kSemiAuto:
			return a_now.burst ? Mode::kBurst : Mode::kFullAuto;
		case Mode::kBurst:
			return a_now.fullAuto ? Mode::kFullAuto : Mode::kSemiAuto;
		case Mode::kFullAuto:
			return Mode::kSemiAuto;
		default:
			return a_now.mode;
		}
	}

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
	inline Shapes::Contour Bullet(double a_left, double a_top, double a_scale)
	{
		const double width = 4.4 * a_scale;
		const double height = 11.0 * a_scale;
		const auto   at = [&](double a_x, double a_y) { return Shapes::Point{ a_left + width * a_x, a_top + height * a_y }; };
		return { at(0.5, 0.0), at(0.8, 0.18), at(1.0, 0.42), at(1.0, 1.0), at(0.0, 1.0), at(0.0, 0.42), at(0.2, 0.18), at(0.5, 0.0) };
	}

	// Bullets side by side next to the lever. A burst has a line under it, because its number is fixed.
	inline Shapes::Shape Mark(int a_bullets, double a_top, double a_scale, bool a_underlined, bool a_selected)
	{
		constexpr double RIGHT_EDGE{ -29.0 };
		const double     width = 4.4 * a_scale;
		const double     pitch = 6.2 * a_scale;

		Shapes::Shape mark{ {}, a_selected ? 1.0 : DIMMED };
		for (int i = 0; i < a_bullets; ++i) {
			mark.contours.push_back(Bullet(RIGHT_EDGE - width - pitch * i, a_top, a_scale));
		}
		if (a_underlined) {
			const double left = RIGHT_EDGE - width - pitch * (a_bullets - 1);
			const double top = a_top + 11.0 * a_scale + 0.9;
			const double bottom = top + 1.2;
			mark.contours.push_back({ { left, top }, { RIGHT_EDGE, top }, { RIGHT_EDGE, bottom }, { left, bottom }, { left, top } });
		}
		return mark;
	}

	// The lever points up at one bullet for semi-auto, or down at three for full auto. On a gun with burst
	// fire, the burst has its own mark, in the middle if the gun has full auto as well.
	inline std::vector<Shapes::Shape> Draw(const Selector& a_selector)
	{
		constexpr double SWING{ 38.0 * std::numbers::pi / 180.0 };
		constexpr double LEFT{ std::numbers::pi };

		const auto mode = a_selector.mode;
		if (mode == Mode::kFixed) {
			return {};
		}
		double angle = LEFT - SWING;
		if (mode == Mode::kSemiAuto) {
			angle = LEFT + SWING;
		} else if (mode == Mode::kBurst && a_selector.fullAuto) {
			angle = LEFT;
		}

		std::vector<Shapes::Shape> shapes{ Lever(angle) };
		if (!a_selector.burst) {
			shapes.push_back(Mark(1, 7.0, 1.0, false, mode == Mode::kSemiAuto));
			shapes.push_back(Mark(3, 24.0, 1.0, false, mode == Mode::kFullAuto));
		} else if (!a_selector.fullAuto) {
			shapes.push_back(Mark(1, 7.0, 1.0, false, mode == Mode::kSemiAuto));
			shapes.push_back(Mark(Burst::ROUNDS, 22.0, 1.0, true, mode == Mode::kBurst));
		} else {
			constexpr double SMALL{ 0.68 };
			shapes.push_back(Mark(1, 6.5, SMALL, false, mode == Mode::kSemiAuto));
			shapes.push_back(Mark(Burst::ROUNDS, 16.2, SMALL, true, mode == Mode::kBurst));
			shapes.push_back(Mark(5, 28.0, SMALL, false, mode == Mode::kFullAuto));
		}
		return shapes;
	}
}
