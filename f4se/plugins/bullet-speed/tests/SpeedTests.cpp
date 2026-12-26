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
	return failures;
}
