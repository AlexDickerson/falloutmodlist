#pragma once

#include <algorithm>
#include <optional>

// Turns one pull of the trigger into a fixed number of shots. The gun itself fires in automatic mode: this
// holds the trigger for the player until the last shot, and then lets go. Knows nothing about the game, so
// it is tested without it.
namespace Burst
{
	inline constexpr int DEFAULT_ROUNDS{ 3 };

	class Trigger
	{
	public:
		// The trigger goes down, for a burst of so many rounds. Returns whether the game should know. A pull during
		// a burst does nothing.
		bool Press(float a_now, int a_rounds)
		{
			held = true;
			if (state == State::kFiring && shots > 0) {
				return false;
			}
			state = State::kFiring;
			rounds = a_rounds;
			shots = 0;
			lastEvent = a_now;
			return true;
		}

		// The trigger is still down. The game starts the next shot from this, so it ends with the burst.
		bool Hold() const { return state == State::kIdle || (state == State::kFiring && shots < rounds); }

		// The player lets go. During a burst, the game hears of it from Update instead.
		bool Release()
		{
			held = false;
			const bool pass = state == State::kIdle;
			if (state == State::kSpent) {
				state = State::kIdle;
			}
			return pass;
		}

		// Every frame. Returns true once per burst, when the game has to be told that the trigger is up.
		bool Update(float a_now, bool a_interrupted)
		{
			if (state != State::kFiring) {
				return false;
			}
			// Before the first shot, holding the trigger can wait for a reload, as with any automatic gun.
			const bool waiting = shots == 0 && held;
			const bool stopped = a_interrupted || a_now - lastEvent > STALL_SECONDS || a_now < lastEvent;
			if (shots < rounds && (waiting || !stopped)) {
				return false;
			}
			state = held ? State::kSpent : State::kIdle;
			endedAt = shots >= rounds ? std::optional{ a_now } : std::nullopt;
			return true;
		}

		// From the first shot to the last, also between two shots of a slow gun.
		bool Firing() const { return state == State::kFiring && shots > 0; }

		// The gun is about to fire. Returns false for a round too many, which a fast gun can start before the
		// release gets through.
		bool Shot(float a_now)
		{
			if (state == State::kFiring) {
				if (shots >= rounds) {
					return false;
				}
				++shots;
				lastEvent = a_now;
				return true;
			}
			return !endedAt || a_now < *endedAt || a_now - *endedAt > SETTLE_SECONDS;
		}

		void Reset() { *this = {}; }

	private:
		enum class State
		{
			kIdle,
			kFiring,
			kSpent,  // the burst is over and the trigger is still down
		};

		// In game time, so they stretch when time is slowed. The slowest automatic guns fire about 4 rounds a second.
		static constexpr float STALL_SECONDS{ 0.5f };
		static constexpr float SETTLE_SECONDS{ 0.15f };

		State                state{ State::kIdle };
		bool                 held{ false };
		int                  rounds{ DEFAULT_ROUNDS };
		int                  shots{ 0 };
		float                lastEvent{ 0.0f };  // the pull or the last shot
		std::optional<float> endedAt;            // when the last full burst ended
	};

	// Semi-auto on a gun that also has automatic fire: one round for each pull. Now and then, after a switch from
	// full auto, the gun's animation asks for a second one.
	class SinglePulls
	{
	public:
		void Press(float a_now)
		{
			// One more pull can wait for the shot before it. Older ones that never fired are forgotten.
			const bool recent = a_now >= lastPull && a_now - lastPull < WAITING_SECONDS;
			waiting = recent ? std::min(waiting + 1, 2) : 1;
			lastPull = a_now;
		}

		bool Shot()
		{
			if (waiting == 0) {
				return false;
			}
			--waiting;
			return true;
		}

		float LastPull() const { return lastPull; }

	private:
		static constexpr float WAITING_SECONDS{ 0.5f };

		int   waiting{ 0 };
		float lastPull{ 0.0f };
	};
}
