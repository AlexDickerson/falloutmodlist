#include "StuckReload.h"

#include <cstdio>
#include <cstdlib>

namespace
{
	void Check(bool a_ok, const char* a_what)
	{
		if (!a_ok) {
			std::printf("FAILED: %s\n", a_what);
			std::exit(1);
		}
	}

	using Do = StuckReload::Do;
}

void StuckReloadTests()
{
	StuckReload stuck;
	Check(stuck.Update(1, true, false, 1.0f) == Do::kNothing, "nothing without a dropped key");

	stuck.Dropped(1);
	Check(stuck.Update(1, true, false, 0.2f) == Do::kNothing, "waits first");
	Check(stuck.Update(1, true, false, 0.2f) == Do::kAsk, "then asks the game");
	Check(stuck.Update(1, true, false, 0.2f) == Do::kNothing, "waits again");
	Check(stuck.Update(1, true, false, 0.2f) == Do::kSend, "then tells the animation");
	Check(stuck.Update(1, true, false, 1.0f) == Do::kNothing, "only once");

	stuck.Dropped(1);
	Check(stuck.Update(1, true, true, 0.1f) == Do::kNothing, "a reload came");
	Check(stuck.Update(1, true, false, 1.0f) == Do::kNothing, "and ends it");

	stuck.Dropped(1);
	Check(stuck.Target() == 1, "diagnostic target before change");
	Check(stuck.Update(2, true, false, 1.0f) == Do::kNothing, "another gun");
	Check(!stuck.Target(), "no target after change");
	Check(stuck.Update(1, true, false, 1.0f) == Do::kNothing, "ends it too");

	stuck.Dropped(1);
	Check(stuck.Update(1, false, false, 1.0f) == Do::kNothing, "not wanted");
	Check(stuck.Update(1, true, false, 1.0f) == Do::kNothing, "is not kept for later");
}
