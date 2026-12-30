#include "Wheel.h"

#include <cstdio>

int WheelTests()
{
	using namespace Wheel;

	int        failures = 0;
	const auto check = [&](bool a_ok, const char* a_what) {
		if (!a_ok) {
			std::printf("FAILED: %s\n", a_what);
			++failures;
		}
	};
	const auto at = [](float a_right, float a_down) {
		Pointer pointer;
		pointer.Move(a_right, a_down);
		return pointer.Chosen();
	};

	check(at(0, -100) == kPrimary2 && at(-20, -100) == kPrimary2 && at(20, -100) == kPrimary2, "up");
	check(at(100, -58) == kSidearm && at(100, 58) == kMelee, "right");
	check(at(0, 100) == kStimpak, "down");
	check(at(-100, 58) == kGrenade && at(-100, -58) == kPrimary1, "left");
	check(at(10, 10) == kNone, "a nudge chooses nothing");

	Pointer pointer;
	pointer.Move(0, -5000);
	check(pointer.Chosen() == kPrimary2, "far up");
	pointer.Move(0, 100);
	check(pointer.Chosen() == kPrimary2, "back near the middle, still up");
	pointer.Move(0, 100);
	check(pointer.Chosen() == kStimpak, "it didn't run off, so down is close");
	pointer.Reset();
	check(pointer.Chosen() == kNone, "opened again");
	return failures;
}
