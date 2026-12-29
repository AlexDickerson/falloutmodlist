#include "Blocks.h"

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

	Blocks     blocks;
	const auto top = blocks.Take(1);
	check(top && top->Number() == 65536 - 256 && top->count == 1, "from the top, but never the number 65535");
	const auto large = blocks.Take(513);
	check(large && large->count == 5 && large->first == top->first - 5, "a set larger than 512 gets what it needs");
	const auto next = blocks.Take(128);
	blocks.Give(*large);
	const auto fits = blocks.Take(300);
	check(fits && fits->count == 3 && fits->first == top->first - 3, "a gap is used again");
	const auto below = blocks.Take(300);
	check(below && below->first == next->first - 3, "a gap that is too small is passed over");
	std::uint32_t count = 0, lowest = Blocks::UNITS;
	while (const auto run = blocks.Take(256)) {
		++count;
		lowest = std::min(lowest, run->first);
	}
	check(blocks.Free() <= 1 && lowest >= Blocks::FIRST, "fills up, and leaves the actors' own numbers alone");
	check(count > 240, "room for far more than 127");

	if (failures == 0) {
		std::printf("all tests passed\n");
	}
	return failures;
}
