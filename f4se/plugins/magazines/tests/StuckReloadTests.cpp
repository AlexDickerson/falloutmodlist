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

	Check(!StuckReload::Eligible(30, 30, 100, false), "full");
	Check(!StuckReload::Eligible(29, 30, 29, false), "no reserve");
	Check(!StuckReload::Eligible(29, 30, 100, true), "real refusal");
	Check(StuckReload::Eligible(29, 30, 100, false), "room and reserve");
	stuck.Remember(1, 5, true);
	Check(stuck.Tick(1, 5, false, false, 0.7f) == Do::kNothing, "wait for recovery");
	Check(stuck.Tick(1, 5, true, false, 0.1f) == Do::kAsk, "checked does not mean started");
	Check(stuck.Tick(1, 5, true, false, 0.31f) == Do::kAsk, "try normal action again after rejection");
	Check(stuck.Tick(1, 5, true, true, 0.01f) == Do::kNothing && !stuck.Target(), "entry ends recovery");
	Check(stuck.Tick(1, 5, true, false, 0.5f) == Do::kNothing, "no second reload");
	stuck.Remember(1, 5, true);
	Check(stuck.Tick(1, 5, true, false, 2.0f) == Do::kNothing && !stuck.Target(), "expires even when ready");
	stuck.Remember(1, 5, true);
	Check(stuck.Tick(1, 4, true, false, 0.4f) == Do::kNothing && !stuck.Target(), "shot cancels");
	stuck.Remember(1, 5, true);
	Check(stuck.Tick(2, 5, true, false, 0.4f) == Do::kNothing && !stuck.Target(), "swap cancels");
	stuck.Remember(1, 5, true);
	stuck.Stop();
	Check(stuck.Tick(1, 5, true, false, 0.4f) == Do::kNothing, "explicit input or menu cancellation");
	stuck.Remember(1, 5, false);
	Check(stuck.Tick(1, 5, true, false, 0.31f) == Do::kAsk, "unchecked normal action first");
	Check(stuck.Tick(1, 5, true, false, 0.31f) == Do::kSend && !stuck.Target(), "old fallback only once");
}
