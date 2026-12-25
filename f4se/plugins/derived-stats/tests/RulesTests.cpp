#include "Rules.h"

#include <array>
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
	check(near(rules.ReloadSpeed(5, 5), 1) && near(rules.ReloadSpeed(1, 5), 0.8f) && near(rules.ReloadSpeed(10, 5), 1.25f), "reloading follows the stat");
	check(near(rules.ReloadSpeed(10, 0), 1) && rules.ReloadSpeed(-50, 20) > 0, "reloading never stops");
	{
		const auto bit = [](int a_slot) { return 1u << (a_slot - 30); };
		const ArmorPiece set{ bit(41) | bit(42) | bit(43) | bit(44) | bit(45), 50 };
		const ArmorPiece chest{ bit(41), 50 };
		const ArmorPiece helmet{ bit(46), 50 };
		const ArmorPiece suit{ bit(33), 0 };
		check(near(ArmorWorn(std::array{ suit, set, helmet }), 50), "a full set counts as its rating, a helmet as nothing");
		check(near(ArmorWorn(std::array{ suit, chest }), 10), "a chest piece alone counts as a fifth");
		check(near(ArmorWorn(std::array{ ArmorPiece{ bit(33), 30 } }), 30), "the body slot covers everything");
		check(PartsCovered(set.slots) == 5 && PartsCovered(bit(33)) == 5 && PartsCovered(chest.slots) == 1 && PartsCovered(helmet.slots) == 0, "a full set covers all five parts");
		check(near(ArmorWorn({}), 0) && near(rules.Needed(0), 0), "no armor needs nothing");
		check(near(rules.Needed(10), 2) && near(rules.Needed(30), 4) && near(rules.Needed(50), 7), "each tier has its need");
	}
	{
		// What is left of the refill after the drain, at Agility 5 in heavy armor.
		const auto net = [&](float a_endurance) {
			const auto [refill, drain] = Rules::Under(rules.Refill(5), rules.TooHeavy(a_endurance, rules.Needed(50)));
			check(refill >= 0.5f && drain >= 0, "the game never sees a refill of zero");
			return refill - drain;
		};
		check(near(net(8), 6) && near(net(7), 6), "enough Endurance costs nothing");
		check(near(net(6), 4) && near(net(5), 2), "a small gap slows the refill");
		check(near(net(4), 0), "three points short, nothing comes back");
		check(near(net(3), -2), "a larger gap drains");
		check(near(Rules::Under(0, 4).drain, 0), "nothing is drained where nothing comes back");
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
