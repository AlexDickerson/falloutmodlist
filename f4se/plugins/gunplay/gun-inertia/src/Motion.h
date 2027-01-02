#pragma once

#include <algorithm>
#include <cmath>

// How far a gun hangs behind the player's movements. Knows nothing about the game, so it can be tested without it.
// Directions are the body's: x right, y forward, z up. Lengths are in game units (1.43 cm), turns in degrees around those
// axes: +x raises the muzzle, +y tips the gun to the right, +z points it to the left.
namespace Motion
{
	struct Settings
	{
		bool  enabled{ true };
		float turning{ 1.0f };   // how much the gun does when the player turns, 0 is nothing
		float moving{ 1.0f };    // ... walks, runs and sprints
		float jumping{ 1.0f };   // ... jumps, falls, lands and draws
		float aimed{ 0.2f };     // the part of all that is left while aiming
		float speed{ 1.0f };     // how fast the gun catches up
		float bounce{ 0.35f };   // 0 stops dead, 1 swings several times
		float weight{ 1.0f };    // how much a gun's weight matters
	};

	// What the player does right now.
	struct Input
	{
		float seconds{ 0.0f };    // since the last one
		float turnRight{ 0.0f };  // degrees a second
		float turnDown{ 0.0f };
		float right{ 0.0f };      // units a second, along the player's own directions
		float forward{ 0.0f };
		float up{ 0.0f };
		bool  inAir{ false };
		bool  aiming{ false };
		bool  ready{ false };     // a gun is up; without one everything goes back to rest
		float gunWeight{ 0.0f };
	};

	// Where the gun is, compared with where its animation has it.
	struct Offset
	{
		float turnX{ 0.0f };
		float turnY{ 0.0f };
		float turnZ{ 0.0f };
		float moveX{ 0.0f };
		float moveY{ 0.0f };
		float moveZ{ 0.0f };
		float aimed{ 0.0f };  // 0 at the hip, 1 at the eye

		bool AtRest() const { return turnX == 0.0f && turnY == 0.0f && turnZ == 0.0f && moveX == 0.0f && moveY == 0.0f && moveZ == 0.0f; }
	};

	// A damped spring. The step is the exact solution, so the motion is the same at any frame rate.
	struct Spring
	{
		float place{ 0.0f };
		float speed{ 0.0f };

		// a_rate in radians a second. a_damping must be above 0 and below 1.
		void Step(float a_goal, float a_rate, float a_damping, float a_seconds)
		{
			const float off = place - a_goal;
			const float fade = a_damping * a_rate;
			const float swing = a_rate * std::sqrt(1.0f - a_damping * a_damping);
			const float left = std::exp(-fade * a_seconds);
			const float c = std::cos(swing * a_seconds);
			const float s = std::sin(swing * a_seconds);
			place = a_goal + left * (off * c + (speed + fade * off) / swing * s);
			speed = left * (speed * c - (a_rate * a_rate * off + fade * speed) / swing * s);
			// Sights must stand truly still at the end.
			if (a_goal == 0.0f && std::abs(place) < 1e-3f && std::abs(speed) < 1e-2f) {
				place = speed = 0.0f;
			}
		}
	};

	// Close to a_value while that is small, and never beyond a_most.
	inline float Limit(float a_value, float a_most) { return a_most * std::tanh(a_value / a_most); }

	inline constexpr float AIM_TIME{ 0.08f };  // how fast the gun comes to the eye

	class Gun
	{
	public:
		void Reset() { *this = Gun{}; }

		Offset Update(const Settings& a_settings, const Input& a_input)
		{
			// After a break, such as a menu or a loading screen, what came before says nothing.
			if (!a_settings.enabled || a_input.seconds > LONGEST) {
				Reset();
				return {};
			}
			if (a_input.seconds <= 0.0f) {
				return last;
			}
			const float seconds = a_input.seconds;

			const float heavy = Heavy(a_input.gunWeight, a_settings.weight);
			const float rate = RATE * a_settings.speed * (1.25f - 0.5f * heavy);
			const float damping = 0.9f - 0.65f * std::clamp(a_settings.bounce, 0.0f, 1.0f);

			// Running straight ahead is only felt as it starts and stops, so this follows the pace.
			pace += (a_input.forward - pace) * (1.0f - std::exp(-seconds / PACE_TIME));

			Input input = a_input.ready ? a_input : Input{};
			const float right = std::clamp(input.turnRight, -FASTEST_TURN, FASTEST_TURN);
			const float down = std::clamp(input.turnDown, -FASTEST_TURN, FASTEST_TURN);
			const float side = std::clamp(input.right, -FASTEST_RUN, FASTEST_RUN);
			const float push = a_input.ready ? std::clamp(a_input.forward - pace, -FASTEST_RUN, FASTEST_RUN) : 0.0f;
			const float rise = input.inAir ? std::clamp(input.up, -FASTEST_FALL, FASTEST_FALL) : 0.0f;

			const float turning = a_settings.turning;
			const float moving = a_settings.moving;
			const float jumping = a_settings.jumping;

			if (a_input.ready) {
				if (wasInAir && !a_input.inAir) {  // landed: the gun goes on down
					moveZ.speed += lastRise * LAND_DROP * jumping;
					turnX.speed += lastRise * LAND_DIP * jumping;
				}
				if (!wasReady) {
					moveZ.speed -= DRAW_DROP * jumping;
					turnX.speed += DRAW_LIFT * jumping;
				}
			}
			wasInAir = a_input.inAir;
			wasReady = a_input.ready;
			lastRise = rise;

			turnZ.Step(right * TURN_LAG * turning, rate, damping, seconds);
			turnX.Step(down * TURN_LAG * turning - rise * RISE_DIP * jumping, rate, damping, seconds);
			turnY.Step(right * TURN_ROLL * turning + side * SIDE_ROLL * moving, rate, damping, seconds);
			moveX.Step(-side * SIDE_LAG * moving, rate, damping, seconds);
			moveY.Step(-push * PUSH_LAG * moving, rate, damping, seconds);
			moveZ.Step(-rise * RISE_LAG * jumping, rate, damping, seconds);

			aimed += ((a_input.aiming ? 1.0f : 0.0f) - aimed) * (1.0f - std::exp(-seconds / AIM_TIME));

			const float share = (1.0f + (a_settings.aimed - 1.0f) * aimed) * (0.7f + 0.6f * heavy);
			last = { Limit(turnX.place, MOST_TURN) * share, Limit(turnY.place, MOST_TURN) * share, Limit(turnZ.place, MOST_TURN) * share,
				Limit(moveX.place, MOST_MOVE) * share, Limit(moveY.place, MOST_MOVE) * share, Limit(moveZ.place, MOST_MOVE) * share, aimed };
			return last;
		}

		// 0 for no weight, 0.5 for a rifle of 8, towards 1 for a heavy gun. a_matters 0 makes all guns rifles.
		static float Heavy(float a_weight, float a_matters)
		{
			const float weight = std::max(a_weight, 0.0f);
			return std::clamp(0.5f + (weight / (weight + RIFLE_WEIGHT) - 0.5f) * a_matters, 0.0f, 1.0f);
		}

		static constexpr float LONGEST{ 0.25f };
		static constexpr float MOST_TURN{ 6.0f };
		static constexpr float MOST_MOVE{ 2.0f };

	private:
		// First guesses, to be judged in the game. The sliders in MCM multiply them.
		static constexpr float RATE{ 13.0f };
		static constexpr float RIFLE_WEIGHT{ 8.0f };
		static constexpr float FASTEST_TURN{ 720.0f };
		static constexpr float FASTEST_RUN{ 600.0f };
		static constexpr float FASTEST_FALL{ 800.0f };
		static constexpr float PACE_TIME{ 0.3f };
		static constexpr float TURN_LAG{ 0.018f };     // degrees for each degree a second
		static constexpr float TURN_ROLL{ 0.008f };
		static constexpr float SIDE_LAG{ 0.0018f };    // units for each unit a second
		static constexpr float SIDE_ROLL{ 0.005f };    // degrees for each unit a second
		static constexpr float PUSH_LAG{ 0.0025f };
		static constexpr float RISE_LAG{ 0.0022f };
		static constexpr float RISE_DIP{ 0.004f };
		static constexpr float LAND_DROP{ 0.035f };
		static constexpr float LAND_DIP{ 0.06f };
		static constexpr float DRAW_DROP{ 8.0f };
		static constexpr float DRAW_LIFT{ 20.0f };

		Spring turnX, turnY, turnZ, moveX, moveY, moveZ;
		float  pace{ 0.0f };
		float  aimed{ 0.0f };
		float  lastRise{ 0.0f };
		bool   wasInAir{ false };
		bool   wasReady{ false };
		Offset last;
	};
}
