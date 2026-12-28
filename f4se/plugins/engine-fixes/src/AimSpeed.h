#pragma once

#include <algorithm>
#include <cmath>
#include <numbers>

// No game code here, so that the tests can use it.
namespace AimSpeed
{
	inline float HalfTangent(float a_degrees)
	{
		return std::tan(a_degrees * std::numbers::pi_v<float> / 360.0f);
	}

	// What to multiply the turning input with while aiming. The game turns at `a_game` times the speed from the hip.
	// To cross the screen as fast as from the hip, it has to be one over the magnification: how much the view is
	// narrowed from `a_hip` to `a_view` degrees, times what a scope's lens magnifies on top (1 without one).
	// `a_share` from 0 to 1 blends from the game's speed to that one.
	inline float Factor(float a_game, float a_hip, float a_view, float a_lens, float a_share)
	{
		if (!(a_game > 0.0f && a_hip > 0.0f && a_hip < 180.0f && a_view > 0.0f && a_view < 180.0f && std::isfinite(a_lens))) {
			return 1.0f;
		}
		const auto matched = HalfTangent(a_view) / HalfTangent(a_hip) / (std::max)(a_lens, 1.0f);
		return std::pow(matched / a_game, std::clamp(a_share, 0.0f, 1.0f));
	}
}
