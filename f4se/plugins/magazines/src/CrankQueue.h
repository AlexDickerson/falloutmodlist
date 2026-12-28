#pragma once

#include <algorithm>
#include <cstdint>
#include <optional>

// A crank gun such as the laser musket queues a crank for a press of the reload key during the one that is playing,
// also when that one fills the gun. The extra crank then loads nothing. This holds back such a press. Knows nothing
// about the game, so it is tested without it.
class CrankQueue
{
public:
	// A press shows up as a crank within this time, or the game didn't take it.
	static constexpr float START_SECONDS{ 0.5f };

	// The reload key went down. a_most: what the gun can hold with the ammo carried. False: don't give the game this press.
	bool Press(std::uint32_t a_loaded, std::uint32_t a_most, bool a_reloading)
	{
		const bool full = a_loaded + queued >= a_most;
		if (full) {
			return !a_reloading && queued == 0;  // at rest the game knows the gun is full
		}
		++queued;
		since = 0.0f;
		return true;
	}

	// Once per frame.
	void Update(std::optional<std::uint32_t> a_weapon, std::uint32_t a_loaded, bool a_reloading, float a_seconds)
	{
		if (a_weapon != weapon) {
			weapon = a_weapon;
			queued = 0;
		} else if (a_loaded > loaded) {
			queued -= std::min(queued, a_loaded - loaded);
		}
		loaded = a_loaded;
		since += a_seconds;
		if (!a_reloading && since > START_SECONDS) {
			queued = 0;
		}
	}

private:
	std::optional<std::uint32_t> weapon;
	std::uint32_t                loaded{ 0 };
	std::uint32_t                queued{ 0 };  // cranks asked for whose round isn't in yet
	float                        since{ 0.0f };
};
