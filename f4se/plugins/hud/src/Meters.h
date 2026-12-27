#pragma once

#include "Text.h"

#include <algorithm>
#include <array>
#include <cmath>
#include <vector>

// Health, radiation and action points at the lower left: when they show and what is drawn, in pixels of the HUD's
// 1280 by 720 stage. Knows nothing about the game, so it is tested without it.
namespace Meters
{
	// All as a share of the full bar, from 0 to 1.
	struct State
	{
		double health{ 1.0 };
		double healing{ 0.0 };  // where health will be once a Stimpak has done its work, 0 for none
		double radiation{ 0.0 };
		double points{ 1.0 };
		int    healthNumber{ 0 };
		int    pointsNumber{ 0 };

		bool operator==(const State&) const = default;
	};

	inline constexpr double FULL{ 0.995 };

	inline bool ShowsHealth(const State& a_state) { return a_state.health < FULL || a_state.radiation > 0.0; }
	inline bool ShowsPoints(const State& a_state) { return a_state.points < FULL; }

	// Appears at once, stays for a moment after the bar is full again, then fades out.
	class Fade
	{
	public:
		static constexpr double STAY{ 2.0 };
		static constexpr double FADE{ 0.5 };

		// How opaque it is, from 0 to 1.
		double Update(bool a_shows, double a_seconds)
		{
			since = a_shows ? 0.0 : std::min(since + a_seconds, STAY + FADE);
			return std::clamp((STAY + FADE - since) / FADE, 0.0, 1.0);
		}

	private:
		double since{ STAY + FADE };  // hidden until there is something to show
	};

	// The game's health bar reads 0 after a start or a load until health first changes. The player's own values
	// stand in until then.
	inline double HealthShare(double a_bar, double a_player) { return a_bar > 0.0 ? a_bar : a_player; }

	// A fade in steps, so it isn't drawn again for changes that nobody can see.
	inline double Stepped(double a_opacity) { return std::ceil(a_opacity * 16.0) / 16.0; }

	// Small changes that nobody can see don't need a new drawing.
	inline double Rounded(double a_share)
	{
		constexpr double STEPS{ 512.0 };
		return std::isfinite(a_share) ? std::round(std::clamp(a_share, 0.0, 1.0) * STEPS) / STEPS : 0.0;
	}

	inline std::vector<Text::Step> Quad(std::array<double, 2> a_1, std::array<double, 2> a_2, std::array<double, 2> a_3, std::array<double, 2> a_4)
	{
		return { { Font::M, { a_1[0], a_1[1] } }, { Font::L, { a_2[0], a_2[1] } }, { Font::L, { a_3[0], a_3[1] } }, { Font::L, { a_4[0], a_4[1] } }, { Font::Z } };
	}

	inline std::vector<Text::Step> Box(double a_left, double a_top, double a_right, double a_bottom)
	{
		return Quad({ a_left, a_top }, { a_right, a_top }, { a_right, a_bottom }, { a_left, a_bottom });
	}

	// Slanted stripes that end exactly at the edges of the area.
	inline std::vector<std::vector<Text::Step>> Stripes(double a_left, double a_top, double a_right, double a_bottom)
	{
		constexpr double WIDTH{ 2.7 };
		constexpr double PITCH{ 5.4 };
		const double     slant = (a_bottom - a_top) * 0.58;

		std::vector<std::vector<Text::Step>> stripes;
		for (double x = a_right; x + slant > a_left; x -= PITCH) {
			const auto at = [&](double a_x) { return std::clamp(a_x, a_left, a_right); };
			const auto bottomLeft = at(x - WIDTH);
			const auto bottomRight = at(x);
			const auto topLeft = at(x - WIDTH + slant);
			const auto topRight = at(x + slant);
			// A cut-off sliver at the left end looks like a fault. A single one stays, so a little radiation still shows.
			const double width = (bottomRight - bottomLeft + topRight - topLeft) / 2.0;
			if (width > 0.0 && (width >= 1.0 || stripes.empty())) {
				stripes.push_back(Quad({ topLeft, a_top }, { topRight, a_top }, { bottomRight, a_bottom }, { bottomLeft, a_bottom }));
			}
		}
		return stripes;
	}

	// One bar with its frame. Y is its middle.
	struct Bar
	{
		static constexpr double LEFT{ -9.0 };
		static constexpr double RIGHT{ 133.0 };
		static constexpr double LINE{ 1.4 };

		double y{ 0.0 };
		double height{ 9.0 };
		double gap{ 1.5 };  // between the frame and the fill

		double Inset() const { return LINE + gap; }
		double Top() const { return y - height / 2.0; }
		double Bottom() const { return y + height / 2.0; }
		double InnerTop() const { return Top() + Inset(); }
		double InnerBottom() const { return Bottom() - Inset(); }
		double At(double a_share) const { return LEFT + Inset() + (RIGHT - LEFT - 2.0 * Inset()) * a_share; }

		std::vector<std::vector<Text::Step>> Frame() const
		{
			return { Box(LEFT, Top(), RIGHT, Top() + LINE), Box(LEFT, Bottom() - LINE, RIGHT, Bottom()),
				Box(LEFT, Top() + LINE, LEFT + LINE, Bottom() - LINE), Box(RIGHT - LINE, Top() + LINE, RIGHT, Bottom() - LINE) };
		}
	};
}
