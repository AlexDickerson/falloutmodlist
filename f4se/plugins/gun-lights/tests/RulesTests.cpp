#include "Rules.h"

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

	check(Rules::KeyCode(0) == 0, "the first place is no key");
	check(Rules::KeyCode(6) == 'L' && Rules::KeyCode(10) == 'U', "the shipped keys are L and U");
	check(Rules::KeyCode(18) == 0xA0, "the last place is left Shift");
	check(Rules::KeyCode(19) == 0 && Rules::KeyCode(-1) == 0, "a place outside the list is no key");

	check(Rules::IsBeam("LaserSightBeam") && Rules::IsBeam("LaserSightBeamHS") && Rules::IsBeam("LaserSightDot:0"), "the base game's names");
	check(Rules::IsBeam("_LaserBeam") && Rules::IsBeam("_LaserDot") && Rules::IsBeam("BeamL:0"), "names of other mods");
	check(!Rules::IsBeam("LaserSightBone:0") && !Rules::IsBeam("LaserSight:0") && !Rules::IsBeam("LaserReflexSight"), "the case and sights stay");
	check(!Rules::IsBeam("") && !Rules::IsBeam("TritiumDot019:0"), "a night sight is no beam by itself");
	check(Rules::IsCylinderBeam("Cylinder.003_Cylinder.003_None") && !Rules::IsCylinderBeam("Cylinder"), "only the one cylinder");

	check(Rules::IsDot("LaserSightDot:0") && Rules::IsDot("_LaserDot") && !Rules::IsDot("LaserSightBeam:0") && !Rules::IsDot("TritiumDot019:0"), "which shapes are a dot");
	const auto blue = Rules::DotColor({ 0.0f, 0.0f, 0.5f });
	check(blue.b > 0.99f && blue.r > 0.1f && blue.r < 0.2f && blue.r == blue.g, "a dot keeps its color, with some white in it");
	check(Rules::DotColor({ 0.0f, 0.0f, 0.0f }).r == 1.0f, "no color becomes red");
	check(Rules::DotShrink(0.0f, 1.0f) == 2.5f && Rules::DotShrink(500.0f, 1.0f) == 2.5f, "small nearby");
	check(Rules::DotShrink(1300.0f, 1.0f) == 2.0f && Rules::DotShrink(9000.0f, 1.0f) == 1.0f, "larger far away, up to the whole shape");
	check(Rules::DotShrink(100.0f, 2.0f) == 1.25f && Rules::DotShrink(100.0f, 9.0f) == 1.0f, "the size setting");

	Rules::Recheck recheck;
	check(!recheck.Due(0.1f, false), "nothing to do right after a look");
	check(recheck.Due(0.0f, true), "a change is handled at once");
	check(!recheck.Due(0.2f, false) && recheck.Due(0.1f, false), "a look every quarter second");

	if (failures == 0) {
		std::puts("all passed");
	}
	return failures;
}
