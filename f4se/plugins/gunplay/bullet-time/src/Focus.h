#pragma once

#include <optional>
#include <utility>

// Decides when time is slow. Knows nothing about the game, so it can be tested without it.

struct Speeds
{
	float world{ 1.0f };          // everything except the player
	float player{ 1.0f };         // the player, their gun included
	float costPerSecond{ 0.0f };  // action points per real second

	bool operator==(const Speeds&) const = default;
};

class Focus
{
public:
	struct Input
	{
		bool                  wanted{ false };       // the key is held, or toggled on
		bool                  aiming{ false };       // looking down the sights right now
		bool                  blocked{ false };      // V.A.T.S., death or another slow time effect
		std::optional<Speeds> gun;                   // empty for a gun without slowdown
		float                 actionPoints{ 0.0f };  // before this frame's cost
		float                 seconds{ 0.0f };       // real time since the last frame
	};

	struct Output
	{
		std::optional<Speeds> speeds;      // empty means normal time
		float                 cost{ 0.0f };  // action points to take this frame
	};

	// Leaving the sights for less than this doesn't end the slowdown, because the game can drop
	// the aiming state for a moment around a shot.
	static constexpr float GRACE_SECONDS{ 0.25f };

	float minimumToStart{ 10.0f };

	void ResetInput(bool a_down)
	{
		Reset();
		wasDown = a_down;
		on = false;
	}

	bool IsWanted(bool a_down, bool a_toggle, bool a_aiming)
	{
		const bool pressed = !std::exchange(wasDown, a_down) && a_down;
		if (!a_toggle) {
			on = false;
			return a_down;
		}
		if (pressed) {
			// A press after the points ran out, or after lowering the gun, starts again.
			on = IsActive() ? false : a_aiming;
			if (on) {
				Reset();
			}
		} else if (!a_aiming && !IsActive()) {
			on = false;
		}
		return on;
	}

	Output Update(const Input& a_in)
	{
		if (!a_in.wanted) {
			spent = false;
		}
		away = a_in.aiming ? 0.0f : away + a_in.seconds;

		const bool aims = a_in.aiming || (active && away < GRACE_SECONDS);
		if (!a_in.wanted || spent || a_in.blocked || !aims || !a_in.gun) {
			active = false;
			return {};
		}
		if (!active) {
			if (a_in.actionPoints < minimumToStart) {
				return {};
			}
			active = true;
			return { a_in.gun, 0.0f };
		}

		const float cost = a_in.gun->costPerSecond * a_in.seconds;
		if (cost > 0.0f && a_in.actionPoints <= cost) {
			// Out of breath. The key must be let go first, so it doesn't flicker as points come back.
			Interrupt();
			return { std::nullopt, a_in.actionPoints > 0.0f ? a_in.actionPoints : 0.0f };
		}
		return { a_in.gun, cost };
	}

	// Ends the slowdown until the key is let go.
	void Interrupt()
	{
		active = false;
		spent = true;
	}

	void Reset()
	{
		active = false;
		spent = false;
		away = 0.0f;
	}

	bool IsActive() const { return active; }

private:
	bool  wasDown{ false };
	bool  on{ false };
	bool  active{ false };
	bool  spent{ false };
	float away{ 0.0f };
};
