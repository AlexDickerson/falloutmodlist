#pragma once

#include "Burst.h"

#include <Shapes.h>

#include <array>
#include <cmath>
#include <numbers>
#include <utility>
#include <vector>

// The fire selector on the ammo counter. Knows nothing about the game, so it is tested without it.
namespace FireModes
{
	enum class Mode
	{
		kFixed,  // no gun, or one with a single mode: there is nothing to select
		kSemiAuto,
		kBurst,
		kFullAuto,
		kFastAuto,  // the second, faster full auto of a gun that has two
	};

	// What the selector shows for the gun in hand.
	struct Selector
	{
		Mode mode{ Mode::kFixed };
		bool burst{ false };
		bool fullAuto{ true };
		int  rounds{ Burst::DEFAULT_ROUNDS };  // in a burst
		bool twoSpeeds{ false };                // full auto comes in a slow and a fast one
		bool semi{ true };                       // false for a gun with nothing but its two full autos

		bool operator==(const Selector&) const = default;
	};

	inline bool Has(const Selector& a_gun, Mode a_mode)
	{
		switch (a_mode) {
		case Mode::kSemiAuto:
			return a_gun.semi;
		case Mode::kBurst:
			return a_gun.burst;
		case Mode::kFullAuto:
			return a_gun.fullAuto;
		case Mode::kFastAuto:
			return a_gun.twoSpeeds;
		default:
			return false;
		}
	}

	// The order in which the key goes through the modes.
	inline Mode Next(const Selector& a_now)
	{
		switch (a_now.mode) {
		case Mode::kSemiAuto:
			return a_now.burst ? Mode::kBurst : Mode::kFullAuto;
		case Mode::kBurst:
			return a_now.fullAuto ? Mode::kFullAuto : Mode::kSemiAuto;
		case Mode::kFullAuto:
			return a_now.twoSpeeds ? Mode::kFastAuto : Mode::kSemiAuto;
		case Mode::kFastAuto:
			return a_now.semi ? Mode::kSemiAuto : Mode::kFullAuto;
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

	inline constexpr double RIGHT_EDGE{ -29.0 };  // of the marks next to the lever
	inline constexpr double DIGIT_WIDTH{ 6.0 };
	inline constexpr double DIGIT_GAP{ 1.8 };

	// From here to the right edge, under a mark that starts at a_top.
	inline Shapes::Contour Underline(double a_left, double a_top, double a_scale)
	{
		const double top = a_top + 11.0 * a_scale + 0.9;
		const double bottom = top + 1.2;
		return { { a_left, top }, { RIGHT_EDGE, top }, { RIGHT_EDGE, bottom }, { a_left, bottom }, { a_left, top } };
	}

	// Bullets side by side next to the lever. A burst has a line under it, because its number is fixed.
	inline Shapes::Shape Mark(int a_bullets, double a_top, double a_scale, bool a_underlined, bool a_selected)
	{
		const double width = 4.4 * a_scale;
		const double pitch = 6.2 * a_scale;

		Shapes::Shape mark{ {}, a_selected ? 1.0 : DIMMED };
		for (int i = 0; i < a_bullets; ++i) {
			mark.contours.push_back(Bullet(RIGHT_EDGE - width - pitch * i, a_top, a_scale));
		}
		if (a_underlined) {
			mark.contours.push_back(Underline(RIGHT_EDGE - width - pitch * (a_bullets - 1), a_top, a_scale));
		}
		return mark;
	}

	// A digit made of straight strokes. They touch but never overlap, because an overlap would be a hole.
	inline std::vector<Shapes::Contour> Digit(int a_digit, double a_left, double a_top, double a_scale)
	{
		// The strokes of each digit: top, upper left, upper right, middle, lower left, lower right, bottom.
		constexpr std::array<std::array<bool, 7>, 10> STROKES{ {
			{ 1, 1, 1, 0, 1, 1, 1 },
			{ 0, 0, 1, 0, 0, 1, 0 },
			{ 1, 0, 1, 1, 1, 0, 1 },
			{ 1, 0, 1, 1, 0, 1, 1 },
			{ 0, 1, 1, 1, 0, 1, 0 },
			{ 1, 1, 0, 1, 0, 1, 1 },
			{ 1, 1, 0, 1, 1, 1, 1 },
			{ 1, 0, 1, 0, 0, 1, 0 },
			{ 1, 1, 1, 1, 1, 1, 1 },
			{ 1, 1, 1, 1, 0, 1, 1 },
		} };
		const auto& [top, upperLeft, upperRight, middle, lowerLeft, lowerRight, bottom] = STROKES[a_digit];

		constexpr double THICK{ 1.8 };
		constexpr double WIDTH{ DIGIT_WIDTH };
		constexpr double HEIGHT{ 11.0 };
		constexpr double MIDDLE{ (HEIGHT - THICK) / 2.0 };

		std::vector<Shapes::Contour> strokes;
		const auto                   box = [&](double a_x0, double a_y0, double a_x1, double a_y1) {
			const auto at = [&](double a_x, double a_y) { return Shapes::Point{ a_left + a_x * a_scale, a_top + a_y * a_scale }; };
			strokes.push_back({ at(a_x0, a_y0), at(a_x1, a_y0), at(a_x1, a_y1), at(a_x0, a_y1), at(a_x0, a_y0) });
		};
		if (top) {
			box(0.0, 0.0, WIDTH, THICK);
		}
		if (middle) {
			box(0.0, MIDDLE, WIDTH, MIDDLE + THICK);
		}
		if (bottom) {
			box(0.0, HEIGHT - THICK, WIDTH, HEIGHT);
		}
		// The upright strokes fill the corners that no level stroke does.
		const auto upright = [&](double a_x, bool a_upper, bool a_lower) {
			if (a_upper) {
				box(a_x, top ? THICK : 0.0, a_x + THICK, middle ? MIDDLE : MIDDLE + THICK);
			}
			if (a_lower) {
				box(a_x, MIDDLE + THICK, a_x + THICK, bottom ? HEIGHT - THICK : HEIGHT);
			}
		};
		upright(0.0, upperLeft, lowerLeft);
		upright(WIDTH - THICK, upperRight, lowerRight);
		return strokes;
	}

	// The burst has its number of bullets if it is 2 or 3. More would not be told apart at a glance, so any other
	// number is written out. The line under it is the same.
	inline Shapes::Shape BurstMark(int a_rounds, double a_top, double a_scale, bool a_selected)
	{
		if (a_rounds == 2 || a_rounds == 3) {
			return Mark(a_rounds, a_top, a_scale, true, a_selected);
		}
		Shapes::Shape mark{ {}, a_selected ? 1.0 : DIMMED };
		double        left = RIGHT_EDGE + DIGIT_GAP * a_scale;
		for (int rest = a_rounds; rest > 0; rest /= 10) {
			left -= (DIGIT_WIDTH + DIGIT_GAP) * a_scale;
			for (auto& stroke : Digit(rest % 10, left, a_top, a_scale)) {
				mark.contours.push_back(std::move(stroke));
			}
		}
		mark.contours.push_back(Underline(left, a_top, a_scale));
		return mark;
	}

	// Two chevrons left of a row of bullets that starts at a_left, for the fast one of two full autos.
	inline void AddFastSign(Shapes::Shape& a_mark, double a_left, double a_top, double a_scale)
	{
		const double width = 4.4 * a_scale;
		const double thick = 2.6 * a_scale;
		const double middle = a_top + 5.5 * a_scale;
		const double bottom = a_top + 11.0 * a_scale;
		for (int i = 1; i <= 2; ++i) {
			const double x = a_left - (width + thick + 1.2) * i;
			a_mark.contours.push_back({ { x, a_top }, { x + thick, a_top }, { x + thick + width, middle }, { x + thick, bottom }, { x, bottom }, { x + width, middle }, { x, a_top } });
		}
	}

	// The lever points up at one bullet for semi-auto, or down at five for full auto. Full auto looks the same on
	// every gun. A burst has its own mark, in the middle if the gun has full auto as well, or else at the bottom.
	// Of two full autos the slow one is in the middle and the fast one, with chevrons, at the bottom. Without
	// semi-auto there are just those two, the slow one on top.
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
		} else if ((mode == Mode::kBurst && a_selector.fullAuto) || (mode == Mode::kFullAuto && a_selector.twoSpeeds)) {
			angle = LEFT;
		}

		constexpr double SMALL{ 0.68 };
		const auto       addTwoSpeeds = [&](std::vector<Shapes::Shape>& a_shapes, double a_slowTop, double a_fastTop) {
			a_shapes.push_back(Mark(5, a_slowTop, SMALL, false, mode == Mode::kFullAuto));
			a_shapes.push_back(Mark(5, a_fastTop, SMALL, false, mode == Mode::kFastAuto));
			AddFastSign(a_shapes.back(), RIGHT_EDGE - (4.4 + 6.2 * 4) * SMALL, a_fastTop, SMALL);
		};
		if (a_selector.twoSpeeds && !a_selector.semi) {
			std::vector<Shapes::Shape> two{ Lever(mode == Mode::kFullAuto ? LEFT + SWING : LEFT - SWING) };
			addTwoSpeeds(two, 11.0, 24.0);
			return two;
		}

		std::vector<Shapes::Shape> shapes{ Lever(angle) };
		if (!a_selector.fullAuto) {
			shapes.push_back(Mark(1, 7.0, 1.0, false, mode == Mode::kSemiAuto));
			shapes.push_back(BurstMark(a_selector.rounds, 22.0, 1.0, mode == Mode::kBurst));
		} else {
			shapes.push_back(Mark(1, 6.5, SMALL, false, mode == Mode::kSemiAuto));
			if (a_selector.burst) {
				shapes.push_back(BurstMark(a_selector.rounds, 16.2, SMALL, mode == Mode::kBurst));
			}
			if (a_selector.twoSpeeds) {
				addTwoSpeeds(shapes, 17.0, 28.0);
			} else {
				shapes.push_back(Mark(5, 28.0, SMALL, false, mode == Mode::kFullAuto));
			}
		}
		return shapes;
	}
}
