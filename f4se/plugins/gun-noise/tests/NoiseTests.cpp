#include "Noise.h"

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

	const NoiseLevels levels{ 200, 75, 10 };
	check(levels.For({ false, false, false }) == 200, "a gun without a suppressor is loud");
	check(levels.For({ false, true, false }) == 200, "a subsonic round alone doesn't help");
	check(levels.For({ true, false, false }) == 75, "a suppressor helps");
	check(levels.For({ true, true, false }) == 10, "a suppressor with a subsonic round is nearly silent");
	check(!levels.For({ false, false, true }), "a silent gun keeps its own noise");
	check(levels.For({ true, false, true }) == 75, "a gun that is silent because of its suppressor counts as suppressed");
	return failures;
}
