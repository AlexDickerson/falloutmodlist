#include "AimSpeed.h"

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
	const auto near = [](float a_value, float a_want) { return std::abs(a_value - a_want) < 1e-3f; };

	using AimSpeed::Factor;
	const float game = 110.0f / 80.0f;  // the game's own speed at a room of 110 without zoom
	check(near(game * Factor(game, 110.0f, 110.0f, 0.0f, 1.0f), 1.0f), "no zoom turns like the hip");
	check(near(game * Factor(game, 110.0f, 110.0f, 10.0f, 1.0f), 0.1f), "a 10x lens turns at a tenth");
	check(near(Factor(game, 110.0f, 110.0f, 10.0f, 0.0f), 1.0f), "0 leaves the game's speed");
	check(near(game * Factor(game, 90.0f, 2.0f * 26.565051f, 0.0f, 1.0f), 0.5f), "a view narrowed to 2x turns at half");
	check(near(game * Factor(game, 110.0f, 110.0f, 4.0f, 0.5f), std::sqrt(game * 0.25f)), "half way lies between");
	check(near(Factor(0.0f, 110.0f, 110.0f, 4.0f, 1.0f), 1.0f), "a speed of 0 is left alone");
	check(near(Factor(game, 0.0f, 110.0f, 4.0f, 1.0f), 1.0f), "so is a view that can't be read");

	if (failures == 0) {
		std::printf("all passed\n");
	}
	return failures == 0 ? 0 : 1;
}
