#pragma once

#include <cstdint>
#include <optional>

// A missed draw gets one retry. A reload may need to wait out a draw or a shot.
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
		loaded.reset();
		weapon = a_weapon;
		asked = false;
		wait = WAIT_SECONDS;
	}

	static bool Eligible(std::uint32_t a_loaded, std::uint32_t a_capacity, std::uint32_t a_carried, bool a_refused)
	{
		return !a_refused && a_loaded < a_capacity && a_loaded < a_carried;
	}

	// A count check is not acceptance. Only a completely dropped key can use the old graph fallback.
	void Remember(std::uint32_t a_weapon, std::uint32_t a_loaded, bool a_checked)
	{
		Dropped(a_weapon);
		loaded = a_loaded;
		checked = a_checked;
		left = 2.0f;
	}

	Do Tick(std::optional<std::uint32_t> a_weapon, std::uint32_t a_loaded, bool a_ready, bool a_reloading, float a_seconds)
	{
		if (!weapon || a_weapon != weapon || a_reloading || loaded != a_loaded || (left -= a_seconds) <= 0.0f) {
			Stop();
			return Do::kNothing;
		}
		wait -= a_seconds;
		if (!a_ready || wait > 0.0f) {
			return Do::kNothing;
		}
		if (asked && !checked) {
			Stop();
			return Do::kSend;
		}
		asked = true;
		wait = WAIT_SECONDS;
		return Do::kAsk;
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
	std::optional<std::uint32_t> loaded;
	float                        left{ 0.0f };
	bool                         checked{ false };
	bool                         asked{ false };
	float                        wait{ 0.0f };
};
