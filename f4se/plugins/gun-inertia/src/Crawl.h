#pragma once

#include "Motion.h"

#include <numbers>

// A low crawl for the first person arms while the player is prone and moving: the left hand leaves the gun, reaches out and
// pulls, and the right hand pushes the gun the other way. Knows nothing about the game, so it can be tested without it.
// Directions, lengths and turns are those of Motion.h.
namespace Crawl
{
	// Ground covered in one reach and pull, in game units. Tied to distance, so the arms never skate.
	inline constexpr float STRIDE{ 56.0f };
	inline constexpr float START_TIME{ 0.12f };
	inline constexpr float STOP_TIME{ 0.12f };  // standing still, the gun settles
	inline constexpr float BUSY_TIME{ 0.06f };  // quick, so that aiming and firing get the gun at once
	inline constexpr float LIFT_TIME{ 0.3f };   // about as long as the game takes to raise or lower a gun

	struct Input
	{
		float seconds{ 0.0f };
		float speed{ 0.0f };     // along the ground, units a second
		bool  prone{ false };
		bool  busy{ false };     // aiming, firing, reloading, or no gun up
		bool  lowered{ false };  // the gun hangs low, where much of the crawl would be below the screen
	};

	struct Pose
	{
		Motion::Offset gun;   // added to the chest, so both arms and the gun go along
		Motion::Offset left;  // the left upper arm on top of that
	};

	class Cycle
	{
	public:
		Pose Update(float a_amount, const Input& a_input)
		{
			const bool moving = a_input.prone && !a_input.busy && a_input.speed > 3.0f;
			if (a_input.seconds > 0.0f) {
				const float time = moving ? START_TIME : a_input.busy ? BUSY_TIME : STOP_TIME;
				weight += ((moving ? 1.0f : 0.0f) - weight) * (1.0f - std::exp(-a_input.seconds / time));
				raise += ((a_input.lowered ? 1.0f : 0.0f) - raise) * (1.0f - std::exp(-a_input.seconds / LIFT_TIME));
				if (moving) {
					phase = std::fmod(phase + a_input.speed * a_input.seconds / STRIDE, 1.0f);
				}
			}
			if (!moving && weight < 1e-3f) {
				weight = 0.0f;
				phase = 0.0f;  // every crawl starts with the hand at the gun
			}
			const float by = weight * a_amount;
			if (by == 0.0f) {
				return {};
			}

			const float turn = phase * 2.0f * std::numbers::pi_v<float>;
			const float reach = 0.5f - 0.5f * std::cos(turn);      // 0 at the gun, 1 stretched out
			const float lift = std::max(0.0f, std::sin(turn));     // off the ground on the way out only
			const float side = std::sin(turn);

			Pose pose;
			pose.gun.moveX = by * 1.2f * side;
			pose.gun.moveY = by * -3.0f * (reach - 0.5f);
			pose.gun.moveZ = by * (-2.0f + 1.0f * std::abs(std::cos(turn)));
			pose.gun.turnY = by * 7.0f * side;
			pose.gun.turnZ = by * -3.0f * side;
			pose.left.turnX = by * (-10.0f * reach + 8.0f * lift);
			pose.left.turnZ = by * 18.0f * reach;
			pose.left.moveY = by * 5.0f * reach;
			// A lowered gun comes up into view, and the reaching hand with it.
			pose.gun.moveZ += by * raise * 2.5f;
			pose.gun.moveY += by * raise * 1.0f;
			pose.left.moveZ = by * raise * 1.5f * reach;
			return pose;
		}

		void Reset() { *this = {}; }

	private:
		float weight{ 0.0f };
		float phase{ 0.0f };
		float raise{ 0.0f };
	};
}
