#pragma once

#include <cstdint>
#include <optional>

// Decides when an empty gun should start to reload by itself. Knows nothing about the game, so it is tested without it.
class AutoReload
{
public:
	struct Gun
	{
		std::uint32_t weapon{ 0 };
		std::uint32_t ammo{ 0 };
		std::uint32_t loaded{ 0 };
		std::uint32_t carried{ 0 };  // includes the loaded rounds

		bool operator==(const Gun&) const = default;
	};

	// A gun that is being drawn reads as empty until the game has filled it, so it has to stay empty for a moment.
	static constexpr float EMPTY_SECONDS{ 0.25f };
	// Time for a reload that the game accepted to show up as one.
	static constexpr float STARTED_SECONDS{ 1.0f };
	// For a gun that stays empty after its reloads. The reload key still works then.
	static constexpr int MOST_STARTS{ 3 };

	// Once per frame. a_ready: the gun is up, and nothing such as a reload is going on.
	// True if the game should be asked to reload now. If it agrees, call Started.
	bool Update(const std::optional<Gun>& a_gun, bool a_ready, float a_seconds)
	{
		if (a_gun != last) {
			last = a_gun;
			wait = EMPTY_SECONDS;
			starts = 0;
		}
		if (!a_gun || a_gun->loaded > 0 || a_gun->carried == 0 || starts >= MOST_STARTS) {
			return false;
		}
		if (!a_ready) {
			wait = EMPTY_SECONDS;
			return false;
		}
		wait -= a_seconds;
		if (wait > 0.0f) {
			return false;
		}
		wait = EMPTY_SECONDS;  // if the game refuses, it is asked again
		return true;
	}

	void Started()
	{
		++starts;
		wait = STARTED_SECONDS;
	}

private:
	std::optional<Gun> last;
	float              wait{ EMPTY_SECONDS };
	int                starts{ 0 };
};
