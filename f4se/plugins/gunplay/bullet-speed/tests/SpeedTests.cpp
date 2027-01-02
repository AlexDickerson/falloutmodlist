#include "Distance.h"
#include "Sound.h"
#include "Speed.h"

#include <cstdio>

int main()
{
	int        failures = 0;
	const auto check = [&](bool a_ok, const char* a_what) {
		if (!a_ok) {
			std::printf("FAILED: %s\n", a_what);
			++failures;
		}
	};

	check(SpeedFactor({ true, 60000.0f }, { true, 15000.0f }) == 0.25f, "a slow round slows a fast shared projectile");
	check(SpeedFactor({ true, 15000.0f }, { true, 60000.0f }) == 4.0f, "a fast round speeds up a slow shared projectile");
	check(SpeedFactor({ true, 60000.0f }, { false, 1000.0f }) == 1.0f, "a round that hits at once has no speed to copy");
	check(SpeedFactor({ false, 1000.0f }, { true, 60000.0f }) == 1.0f, "a beam stays as it is");
	check(SpeedFactor({ true, 0.0f }, { true, 60000.0f }) == 1.0f, "no division by zero");
	check(SpeedFactor({ true, 60000.0f }, { true, 0.0f }) == 1.0f, "a round without a speed can't stop the bullet");
	check(SpeedFactor({ true, 60000.0f }, { true, 3000.0f }) == 1.0f, "a missile in an underbarrel launcher can't slow the rifle's bullet");
	check(SpeedFactor({ true, 60000.0f }, { true, 12000.0f }) == 1.0f, "a gyrojet is no bullet");
	check(SpeedFactor({ true, 60000.0f }, { true, 14000.0f }) < 0.25f, ".455 still counts as a bullet");

	check(DistanceAtImpact(900.0f, 467.0f, { 0, 0, 0 }, { 100, 0, 0 }) == 1000.0f, "only the way to the target counts, not the whole step");
	check(DistanceAtImpact(0.0f, 467.0f, { 1, 2, 3 }, { 1, 2, 3 }) == 0.0f, "a hit at the muzzle has no distance");
	check(DistanceAtImpact(900.0f, 467.0f, { 0, 0, 0 }, { 0, 5000, 0 }) == 1367.0f, "never farther than the game's own number");
	check(DistanceAtImpact(900.0f, -1.0f, { 0, 0, 0 }, { 0, 50, 0 }) == 900.0f, "a broken step length changes nothing");

	int        crack{}, plain{}, rocket{};
	const auto sound = [&](int* a_fired, int* a_round) { return PassBySound<int>(a_fired, a_round, &crack, &plain); };
	check(sound(&plain, &crack) == &crack, "a fast round cracks on a slow shared projectile");
	check(sound(&crack, &plain) == &plain, "a slow round doesn't crack on a fast shared projectile");
	check(sound(&rocket, &crack) == &rocket, "a rocket keeps its sound while a rifle round is loaded");
	check(sound(&crack, &rocket) == &crack, "a launcher round doesn't give a bullet its sound");
	check(sound(nullptr, &crack) == nullptr, "a silent projectile stays silent");
	check(sound(&crack, nullptr) == &crack, "a silent round changes nothing");
	check(PassBySound<int>(&plain, &crack, nullptr, nullptr) == &plain, "nothing changes before the sounds are known");
	return failures;
}
