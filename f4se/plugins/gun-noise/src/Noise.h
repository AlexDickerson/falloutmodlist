#pragma once

#include <optional>

// How loud a shot is to enemies. Knows nothing about the game, so it can be tested without it.

struct Shot
{
	bool suppressed{ false };
	bool subsonic{ false };  // the loaded round
	bool silentGun{ false };  // makes no real noise even without a suppressor, such as the Syringer
};

struct NoiseLevels
{
	int unsuppressed{ 200 };
	int suppressed{ 75 };
	int suppressedSubsonic{ 10 };

	// Empty leaves the game's own noise alone.
	std::optional<int> For(const Shot& a_shot) const
	{
		if (a_shot.suppressed) {
			return a_shot.subsonic ? suppressedSubsonic : suppressed;
		}
		if (a_shot.silentGun) {
			return std::nullopt;
		}
		return unsuppressed;
	}
};
