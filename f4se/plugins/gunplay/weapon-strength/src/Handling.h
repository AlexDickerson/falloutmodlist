#pragma once

#include <algorithm>
#include <cmath>
#include <numbers>

// How Strength changes the handling of a gun. Knows nothing about the game, so it can be tested without it.

struct Handling
{
	float recoil{ 1.0f };        // multiplies the kick of each shot from the hip
	float recoilAimed{ 1.0f };   // the same while aiming
	float spread{ 1.0f };        // multiplies the cone of fire
	float scopeSway{ 1.0f };     // multiplies the game's own sway in scopes
	float driftDegrees{ 0.0f };  // how far the aim wanders to each side

	bool operator==(const Handling&) const = default;
};

struct Penalties
{
	// For the first missing point. Each further point adds half of this more than the one before it.
	float recoil{ 0.35f };
	float recoilAimed{ 0.60f };
	float spread{ 0.20f };
	float driftDegrees{ 0.4f };
	float maxMissing{ 5.0f };

	// The most that spare Strength can take off recoil and scope sway.
	float maxBonus{ 0.15f };

	// Each spare point is worth this much of the one before it.
	static constexpr float BONUS_FALLOFF{ 0.6f };

	Handling For(float a_strength, float a_needed) const
	{
		Handling result;
		if (a_needed <= 0.0f) {
			return result;
		}
		const float missing = std::min(a_needed - a_strength, maxMissing);
		if (missing > 0.0f) {
			const float steps = missing * (missing + 3.0f) / 4.0f;  // 1, 2.5, 4.5, 7, 10
			result.recoil += recoil * steps;
			result.recoilAimed += recoilAimed * steps;
			result.spread += spread * steps;
			result.driftDegrees = driftDegrees * steps;
		} else {
			const float bonus = maxBonus * (1.0f - std::pow(BONUS_FALLOFF, a_strength - a_needed));
			result.recoil -= bonus;
			result.recoilAimed -= bonus;
			result.scopeSway -= bonus;
		}
		return result;
	}
};

// Slow, irregular wandering of the aim.
class Drift
{
public:
	struct Turn
	{
		float pitch{ 0.0f };  // radians
		float yaw{ 0.0f };
	};

	// How far to turn the aim this frame. It eases in and out, and ends where it started, so it never turns the player.
	Turn Update(float a_degrees, float a_seconds)
	{
		if (!(a_seconds > 0.0f)) {
			return {};
		}
		size += (a_degrees * std::numbers::pi_v<float> / 180.0f - size) * (1.0f - std::exp(-a_seconds / EASE_SECONDS));
		if (a_degrees <= 0.0f && size < 0.00001f) {
			size = 0.0f;
			time = 0.0f;  // the next time starts from the middle again
		} else {
			time = std::fmod(time + a_seconds, PERIOD_SECONDS);
		}

		const Turn now{ size * Wave(0.4f, 0.7f), size * Wave(0.3f, 0.5f) };
		const Turn turn{ now.pitch - last.pitch, now.yaw - last.yaw };
		last = now;
		return turn;
	}

private:
	static constexpr float EASE_SECONDS{ 0.2f };
	static constexpr float PERIOD_SECONDS{ 10.0f };  // every wave below fits in it a whole number of times

	// From -1 to 1, and 0 at the start.
	float Wave(float a_slow, float a_fast) const
	{
		constexpr float turn = 2.0f * std::numbers::pi_v<float>;
		return 0.6f * std::sin(turn * a_slow * time) + 0.4f * std::sin(turn * a_fast * time);
	}

	float size{ 0.0f };
	float time{ 0.0f };
	Turn  last;
};
