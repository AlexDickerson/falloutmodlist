#include "CrankQueue.h"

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
}

void CrankQueueTests()
{
	CrankQueue crank;  // two cranks
	crank.Update(1, 0, false, 0.1f);
	Check(crank.Press(0, 2, false), "the first crank");
	crank.Update(1, 0, true, 0.7f);
	crank.Update(1, 1, true, 0.1f);
	Check(crank.Press(1, 2, true), "the second, pressed as the first ends");
	crank.Update(1, 1, true, 0.5f);
	Check(!crank.Press(1, 2, true), "no third while the second plays");
	crank.Update(1, 2, true, 0.5f);
	Check(!crank.Press(2, 2, true), "nor after its round is in");
	crank.Update(1, 2, false, 1.0f);
	Check(crank.Press(2, 2, false), "at rest a full gun's key is the game's business");

	crank.Update(1, 0, false, 1.0f);
	Check(crank.Press(0, 2, false), "mashed: first");
	Check(crank.Press(0, 2, false), "mashed: second");
	Check(!crank.Press(0, 2, false), "mashed: a third is held back before the crank shows");

	crank.Update(1, 0, false, 1.0f);
	Check(crank.Press(0, 2, false) && crank.Press(0, 2, false), "cranks the game never played are forgotten");
	crank.Update(2, 1, false, 0.1f);
	Check(crank.Press(1, 2, false), "and so are another gun's");
}
