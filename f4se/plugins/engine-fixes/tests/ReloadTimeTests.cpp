#include "ReloadTime.h"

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
	const auto near = [](std::optional<float> a_value, float a_want) { return a_value && std::abs(*a_value - a_want) < 1e-4f; };

	using ReloadTime::Move;
	check(near(Move(3.333f, false, 3.333f), 3.033f), "an event at the end moves earlier");
	check(near(Move(0.0f, true, 3.333f), -0.3f), "also one counted from the end");
	check(near(Move(-0.007f, true, 3.333f), -0.3f), "also one a rounding step before it");
	check(near(Move(3.4f, false, 3.333f), 3.033f), "also one past the end, which the game plays at the end");
	check(!Move(3.263f, false, 3.333f), "0.07 s to spare is left alone");
	check(!Move(-0.1f, true, 3.333f), "0.1 s to spare is left alone");
	check(!Move(3.033f, false, 3.333f), "a moved event isn't moved again");
	check(!Move(-0.3f, true, 3.333f), "nor one counted from the end");
	check(!Move(0.2f, false, 0.2f), "a clip shorter than the lead is left alone");
	check(!Move(0.0f, true, 0.0f), "a length that couldn't be read changes nothing");

	using ReloadTime::Is;
	check(Is("reloadComplete", "reloadcomplete") && Is("ReloadEnd", "reloadend"), "the event, in any case");
	check(!Is("reloadEnd", "reloadcomplete") && !Is("reloadCompleteX", "reloadcomplete") && !Is("", "reloadend"), "no other event");

	using ReloadTime::At;
	using ReloadTime::Swap;
	check(At(-0.5f, true, 2.0f) == 1.5f && At(1.0f, false, 2.0f) == 1.0f && At(3.0f, false, 2.0f) == 2.0f, "when a trigger fires");
	check(Swap(1.00f, 0, 1.03f, 1), "reloadEnd just after initiateStart changes places");
	check(!Swap(1.03f, 0, 1.00f, 1), "and isn't changed back");
	check(Swap(1.0f, 0, 1.0f, 1), "at the same time, the one listed later is late");
	check(!Swap(1.0f, 1, 1.0f, 0), "but not one listed first");
	check(!Swap(1.0f, 0, 1.5f, 1), "a long gap is left alone");

	return failures;
}
