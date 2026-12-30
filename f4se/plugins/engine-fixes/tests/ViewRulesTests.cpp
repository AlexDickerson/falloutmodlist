#include "ViewRules.h"

#include <cstdio>
#include <initializer_list>

int main()
{
	int        failures = 0;
	const auto check = [&](bool a_ok, const char* a_what) {
		if (!a_ok) {
			std::printf("FAILED: %s\n", a_what);
			++failures;
		}
	};

	using namespace ViewRules;
	check(!Locked(nullptr), "missing plugin or export");
	check(!Locked([] { return false; }), "standing");
	const bool prone = Locked([] { return true; });
	for (const bool reload : { false, true }) {
		const Locks normal{ reload, false };
		check(normal.BlockThirdPerson() == reload && normal.BlockFirstPerson() == reload, "reload alone");
		const Locks low{ reload, prone };
		check(low.BlockThirdPerson(), "prone with reload lock on or off");
		check(low.BlockFirstPerson() == reload, "only reload prevents returning to first person");
	}

	Toggle key;
	check(!key.Block(false, true, true), "normal down");
	check(key.Block(true, false, true), "enter lock during hold");
	check(key.Block(false, false, true), "held past recovery");
	check(key.Block(false, false, false), "release after recovery");
	check(!key.Block(false, true, true) && !key.Block(false, false, false), "next tap works");
	check(key.Block(true, true, true), "down during lock");
	check(key.Block(false, false, false), "up outside lock");
	check(key.Block(true, true, true) && key.Block(true, false, false), "tap wholly inside lock");
	check(!key.Block(false, true, true) && key.Block(true, false, false), "lock begins on release");
	check(key.Block(true, true, true) && !key.Block(false, true, true), "fresh down after a missed release");
	return failures != 0;
}
