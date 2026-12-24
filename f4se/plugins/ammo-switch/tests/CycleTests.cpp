#include "Cycle.h"

#include <cstdio>
#include <set>

int main()
{
	int standard = 0, ap = 0, hp = 0, other = 0;
	const std::vector<int*> group{ &standard, &ap, &hp };

	std::set<int*> stock{ &standard, &ap, &hp };
	const auto     inStock = [&](int* a_ammo) { return stock.contains(a_ammo); };

	int        failures = 0;
	const auto check = [&](bool a_ok, const char* a_what) {
		if (!a_ok) {
			std::printf("FAILED: %s\n", a_what);
			++failures;
		}
	};

	check(NextAmmo(group, &standard, inStock) == &ap, "goes to the next type");
	check(NextAmmo(group, &hp, inStock) == &standard, "wraps around");
	check(NextAmmo<int>(group, nullptr, inStock) == &standard, "no current ammo starts at the top");
	check(NextAmmo(group, &other, inStock) == &standard, "unlisted current ammo starts at the top");

	stock = { &standard, &hp };
	check(NextAmmo(group, &standard, inStock) == &hp, "skips a type that is out of stock");
	stock = { &standard };
	check(NextAmmo(group, &standard, inStock) == nullptr, "nothing else carried");
	check(NextAmmo(group, &ap, inStock) == &standard, "leaves a type that ran out");
	stock.clear();
	check(NextAmmo(group, &ap, inStock) == nullptr, "nothing carried");
	check(NextAmmo<int>({}, &ap, inStock) == nullptr, "empty group");

	return failures;
}
