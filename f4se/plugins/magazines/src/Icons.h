#pragma once

#include <Shapes.h>

#include <algorithm>
#include <cstddef>

// The shapes of the magazine icons on the ammo counter. Knows nothing about the game, so it is tested without it.
namespace Icons
{
	using Shapes::Contour;
	using Shapes::Shape;

	// The counter's reserve number is a text field of 52 by 46. The icons go where its digits are.
	inline constexpr double LEFT{ 2.0 };
	inline constexpr double WIDTH{ 48.0 };
	inline constexpr double TOP{ 9.0 };
	inline constexpr double HEIGHT{ 24.0 };

	inline constexpr std::size_t MOST{ 8 };  // more than this would be too narrow to read

	// A curved box magazine, from a_from to a_to of its height, where 0 is its top.
	inline Contour Body(double a_x, double a_width, double a_curve, double a_from, double a_to)
	{
		constexpr int STEPS{ 6 };
		Contour       points;
		const auto    add = [&](double a_side, int a_step) {
			const double t = a_from + (a_to - a_from) * a_step / STEPS;
			points.push_back({ a_x + a_side + a_curve * t * t, TOP + HEIGHT * t });
		};
		for (int i = 0; i <= STEPS; ++i) {
			add(0.0, i);
		}
		for (int i = STEPS; i >= 0; --i) {
			add(a_width, i);
		}
		points.push_back(points.front());
		return points;
	}

	inline bool NeedsText(bool a_told, std::size_t a_slots, bool a_visible)
	{
		return !a_told || a_slots == 0 || !a_visible;
	}

	// Says why a reload was refused: the magazines blink, and a line across them shows how full the gun's own is.
	struct Refusal
	{
		double level{ 0.0 };  // a share from 0 to 1, and 0 for no line
		bool   dim{ false };

		bool operator==(const Refusal&) const = default;
	};

	struct Magazine
	{
		double full{ 0.0 };     // a share from 0 to 1
		bool   other{ false };  // not the ammo that goes in next

		bool operator==(const Magazine&) const = default;
	};

	inline constexpr double OTHER_ALPHA{ 0.45 };

	// One icon for each of a_slots magazines: an outline, filled from the bottom as far as the magazine is full. First those
	// that go in next, then the fainter ones with other ammo, each the fullest first. a_magazines has those with rounds in
	// them; the rest are empty.
	inline std::vector<Shape> Draw(std::vector<Magazine> a_magazines, std::size_t a_slots, const Refusal& a_refusal = {})
	{
		std::vector<Shape> shapes;
		if (a_slots == 0) {
			return shapes;
		}
		std::ranges::sort(a_magazines, [](const Magazine& a_left, const Magazine& a_right) {
			return a_left.other != a_right.other ? a_right.other : a_left.full > a_right.full;
		});

		const double pitch = std::min(12.0, WIDTH / static_cast<double>(a_slots));
		const double width = pitch * 0.6;
		const double curve = width * 0.35;
		const double line = std::min(1.0, width * 0.2);
		const double first = LEFT + (WIDTH - pitch * static_cast<double>(a_slots) + pitch - width - curve) / 2.0;
		for (std::size_t i = 0; i < a_slots; ++i) {
			const double x = first + pitch * static_cast<double>(i);
			const double top = line / HEIGHT;
			const double bottom = 1.0 - top;
			const auto   magazine = i < a_magazines.size() ? a_magazines[i] : Magazine{};
			const double alpha = magazine.other ? OTHER_ALPHA : 1.0;
			shapes.push_back({ { Body(x, width, curve, 0.0, 1.0), Body(x + line, width - 2.0 * line, curve, top, bottom) }, alpha });

			const double full = std::clamp(magazine.full, 0.0, 1.0);
			if (full > 0.0) {
				shapes.push_back({ { Body(x + line, width - 2.0 * line, curve, bottom - (bottom - top) * full, bottom) }, alpha });
			}
		}
		if (a_refusal.dim) {
			for (auto& shape : shapes) {
				shape.alpha = 0.3;
			}
		}
		if (a_refusal.level > 0.0) {
			constexpr double THICK{ 1.5 };
			const double     left = std::max(LEFT, first - 3.0);
			const double     right = std::min(LEFT + WIDTH, first + pitch * static_cast<double>(a_slots - 1) + width + curve + 3.0);
			const double     y = std::min(TOP + HEIGHT * (1.0 - std::clamp(a_refusal.level, 0.0, 1.0)), TOP + HEIGHT - THICK);
			shapes.push_back({ { { { left, y }, { right, y }, { right, y + THICK }, { left, y + THICK }, { left, y } } } });
		}
		return shapes;
	}
}
