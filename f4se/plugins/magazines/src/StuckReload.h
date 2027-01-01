#pragma once

#include <cstdint>
#include <optional>

// Sometimes, mostly in third person, the game drops the reload key: it never even checks whether the gun can be
// reloaded, and pressing again doesn't help. This decides when to step in. Knows nothing about the game, so it is
// tested without it.
class StuckReload
{
public:
	enum class Do
	{
		kNothing,
		kAsk,   // ask the game to reload, the way an empty gun reloading by itself does
		kSend,  // that didn't start it either, so tell the animation to start the reload
	};

	// Time for a reload to show up as one.
	static constexpr float WAIT_SECONDS{ 0.3f };

	// The reload key was let go, and the game never checked whether the gun in hand can be reloaded.
	void Dropped(std::uint32_t a_weapon)
	{
		weapon = a_weapon;
		asked = false;
		wait = WAIT_SECONDS;
	}

	std::optional<std::uint32_t> Target() const { return weapon; }

	void Stop() { weapon.reset(); }

	// Once per frame. a_weapon: the gun in hand. a_wanted: it is up, at rest, not full, and there are rounds to load.
	Do Update(std::optional<std::uint32_t> a_weapon, bool a_wanted, bool a_reloading, float a_seconds)
	{
		if (!weapon) {
			return Do::kNothing;
		}
		if (a_reloading || a_weapon != weapon) {
			Stop();
			return Do::kNothing;
		}
		wait -= a_seconds;
		if (wait > 0.0f) {
			return Do::kNothing;
		}
		if (!a_wanted) {
			Stop();
			return Do::kNothing;
		}
		if (!asked) {
			asked = true;
			wait = WAIT_SECONDS;
			return Do::kAsk;
		}
		Stop();
		return Do::kSend;
	}

private:
	std::optional<std::uint32_t> weapon;
	bool                         asked{ false };
	float                        wait{ 0.0f };
};
