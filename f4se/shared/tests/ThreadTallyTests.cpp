#include "ThreadTally.h"

#include <cstdio>
#include <string>

int CheckThreadTally()
{
	int        failures = 0;
	const auto check = [&](bool a_ok, const char* a_what) {
		if (!a_ok) {
			std::printf("FAILED: %s\n", a_what);
			++failures;
		}
	};

	ThreadTally tally;
	std::string reported;
	for (int run = 1; run <= 1000; ++run) {
		if (const auto count = tally.Add("switch", run == 7 || run == 8)) {
			reported += std::to_string(count->runs) + ":" + std::to_string(count->elsewhere) + " ";
		}
	}
	check(reported == "1:0 7:1 10:2 100:2 1000:2 ", "reports at powers of ten and the first time elsewhere");

	const auto other = tally.Add("equip", true);
	check(other && other->runs == 1 && other->elsewhere == 1, "each piece of work has its own count");
	return failures;
}
