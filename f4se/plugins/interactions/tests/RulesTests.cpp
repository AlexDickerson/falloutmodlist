#include "Rules.h"

#include <cstdio>

int main()
{
	using namespace Rules;
	int        failures = 0;
	const auto check = [&](bool a_ok, const char* a_what) {
		if (!a_ok) {
			std::printf("FAILED: %s\n", a_what);
			++failures;
		}
	};

	check(PromptFor(KindOfAid(true, false)) == Prompt::kEat, "food is eaten");
	check(PromptFor(KindOfAid(true, true)) == Prompt::kDrink, "a drink that also counts as food is drunk");
	check(PromptFor(KindOfAid(false, false)) == Prompt::kUse, "a Stimpak is used");

	check(Junk(true, false, false) == Breaks::kGlass, "a drinking glass");
	check(Junk(false, true, false) == Breaks::kCeramic, "a coffee cup");
	check(Junk(true, true, false) == Breaks::kGlass, "a vase of both sounds like glass");
	check(Junk(true, false, true) == Breaks::kNot, "a camera only has a lens");
	check(Junk(false, false, false) == Breaks::kNot, "no components, nothing known");

	check(IsBottle("Props\\NukaCola\\NukaColaBottle01.nif"), "a Nuka-Cola");
	check(!IsBottle("Props\\WaterCan.nif") && !IsBottle(""), "a can");
	check(!IsBottle("Props\\BottleDogWhistle.nif"), "a dog whistle");

	check(IsHeard(100, 75) && IsHeard(100, -1), "louder than a suppressed gun or a knife");
	check(!IsHeard(100, 200), "a loud gun gives the shooter away");

	if (failures == 0) {
		std::puts("all passed");
	}
	return failures;
}
