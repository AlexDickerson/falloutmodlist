#pragma once

#include "Motion.h"

#include <numbers>

// A low crawl for the first person arms while the player is prone and moving. The arms are bent with the elbows out, and
// reach and pull in turn. The right hand carries the gun level, on its side. Knows nothing about the game, so it can be
// tested without it. Directions and lengths are those of Motion.h.
namespace Crawl
{
	// Ground covered while each arm reaches and pulls once, in game units. Tied to distance, so the arms never skate.
	inline constexpr float STRIDE{ 56.0f };
	inline constexpr float START_TIME{ 0.2f };
	inline constexpr float STOP_TIME{ 0.2f };
	inline constexpr float BUSY_TIME{ 0.06f };  // quick, so that aiming and firing get the gun at once
	inline constexpr float GUN_ROLL{ -90.0f };  // around forward: the right side, with the ejection port, faces up
	inline constexpr float GUN_YAW{ 45.0f };    // then around up: the muzzle points left, in line with the right forearm

	struct Input
	{
		float seconds{ 0.0f };
		float speed{ 0.0f };     // along the ground, units a second
		bool  prone{ false };
		bool  busy{ false };     // aiming, firing, reloading, or no gun up
	};

	// Where a wrist is, seen from the eye.
	struct Hand
	{
		float x{ 0.0f };
		float y{ 0.0f };
		float z{ 0.0f };
	};

	struct Pose
	{
		float weight{ 0.0f };  // 0: the animation as it is
		Hand  right;
		Hand  left;
		Hand  view;         // how far the head shifts
		float roll{ 0.0f };  // and tips, in degrees; positive is to the right
	};

	class Cycle
	{
	public:
		Pose Update(float a_amount, float a_view, const Input& a_input)
		{
			const bool moving = a_input.prone && !a_input.busy && a_input.speed > 3.0f;
			if (a_input.seconds > 0.0f) {
				const float time = moving ? START_TIME : a_input.busy ? BUSY_TIME : STOP_TIME;
				weight += ((moving ? 1.0f : 0.0f) - weight) * (1.0f - std::exp(-a_input.seconds / time));
				if (moving) {
					phase = std::fmod(phase + a_input.speed * a_input.seconds / STRIDE, 1.0f);
				}
			}
			if (!moving && weight < 1e-3f) {
				weight = 0.0f;
				phase = 0.0f;
			}
			if (weight == 0.0f || a_amount <= 0.0f) {
				return {};
			}

			const float turn = phase * 2.0f * std::numbers::pi_v<float>;
			const float reach = -std::cos(turn) * a_amount;                        // the right arm; the left one is opposite
			const float rightLift = std::max(0.0f, std::sin(turn)) * a_amount;     // off the ground on the way out only
			const float leftLift = std::max(0.0f, -std::sin(turn)) * a_amount;

			return { weight,
				{ 14.0f, 26.0f + 7.0f * reach, -12.0f + 8.0f * rightLift },
				{ -16.0f, 26.0f - 9.0f * reach, -15.0f + 8.0f * leftLift },
				// The head goes over to the elbow that pulls, and comes up and forward with each pull.
				{ -2.5f * std::sin(turn) * a_view, 1.5f * std::abs(std::sin(turn)) * a_view, (2.5f * std::abs(std::sin(turn)) - 1.5f) * a_view },
				-3.0f * std::sin(turn) * a_view };
		}

		void Reset() { *this = {}; }

	private:
		float weight{ 0.0f };
		float phase{ 0.0f };
	};
}
