#include "Rules.h"

#include <cmath>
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
	const auto near = [](float a_left, float a_right) { return std::abs(a_left - a_right) < 0.0005f; };

	const Rules rules;
	check(near(rules.Pool(1), 60) && near(rules.Pool(5), 100) && near(rules.Pool(10), 150), "the pool follows Endurance");
	check(near(rules.Refill(1), 2) && near(rules.Refill(10), 11), "the refill follows Agility");
	check(near(rules.Carry(5, 5), 250), "an average character carries what the base game allows");
	check(rules.Carry(6, 5) - rules.Carry(5, 5) > rules.Carry(5, 6) - rules.Carry(5, 5), "Strength counts for more than Endurance");
	{
		// The game gives pool x percent. With the factor, the pool must not matter any more.
		const auto perSecond = [&](float a_agility, float a_pool, float a_percent) {
			return a_pool * a_percent / 100.0f * rules.RefillFactor(a_agility, a_pool, a_percent);
		};
		check(near(perSecond(5, 60, 6), 6) && near(perSecond(5, 150, 6), 6), "a bigger pool refills no faster");
		check(near(perSecond(5, 100, 3), 6), "another base rate makes no difference");
		check(near(rules.RefillFactor(5, 0, 6), 1) && near(rules.RefillFactor(5, 100, 0), 1), "no division by zero");
	}
	{
		Rules odd;
		odd.poolBase = 0;
		odd.carryBase = 0;
		check(odd.Pool(-3) == 0.0f && odd.Carry(-3, -3) == 0.0f, "drained stats never give less than nothing");
	}

	if (failures == 0) {
		std::puts("all passed");
	}
	return failures;
}
