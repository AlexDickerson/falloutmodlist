#pragma once

#include <cmath>
#include <optional>

// Decides the reload speed that the animations are given. Knows nothing about the game, so it is tested without it.
//
// The game writes that speed when a gun is taken in hand, and Derived Stats then multiplies it. So whatever was written
// last by someone else is the normal speed, and this only divides it for as long as a reload should be slow.
class SlowReload
{
public:
	// The end of the animation comes after the gun is filled, so a new speed waits until the reload is well over.
	static constexpr float SETTLE_SECONDS{ 0.5f };

	// A save can hold a slow speed from before. a_plain is what the game itself would write.
	void Loaded() { fresh = true; }

	// Once per frame with a gun in hand. a_times: how many times as long the next reload should take.
	// Returns the speed to write, if it has to change.
	std::optional<float> Update(float a_now, float a_plain, float a_times, bool a_reloading, float a_seconds)
	{
		if (fresh) {
			fresh = false;
			times = 1.0f;
			wait = SETTLE_SECONDS;
			normal = written = a_plain;
			return a_plain;
		}
		if (!Same(a_now, written)) {
			normal = written = a_now;
			times = 1.0f;
			wait = SETTLE_SECONDS;  // Derived Stats may still change it
		}
		if (a_reloading || a_times == times) {
			wait = SETTLE_SECONDS;
			return std::nullopt;
		}
		wait -= a_seconds;
		if (wait > 0.0f) {
			return std::nullopt;
		}
		wait = SETTLE_SECONDS;
		times = a_times;
		written = normal / times;
		return written;
	}

	float Times() const { return times; }

private:
	static bool Same(float a_left, float a_right) { return std::abs(a_left - a_right) < 0.0005f; }

	bool  fresh{ true };
	float normal{ 1.0f };
	float written{ 1.0f };
	float times{ 1.0f };
	float wait{ SETTLE_SECONDS };
};
