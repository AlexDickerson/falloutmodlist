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

	using ReloadTime::IsReloadComplete;
	check(IsReloadComplete("reloadComplete") && IsReloadComplete("ReloadComplete"), "the event, in any case");
	check(!IsReloadComplete("reloadEnd") && !IsReloadComplete("reloadCompleteX") && !IsReloadComplete(""), "no other event");

	return failures;
}
