#include "Blocks.h"
#include "Cells.h"

#include <cstdio>
#include <sstream>

int main()
{
	int        failures = 0;
	const auto check = [&](bool a_ok, const char* a_what) {
		if (!a_ok) {
			std::printf("FAILED: %s\n", a_what);
			++failures;
		}
	};
	using Cells::Cell;

	check(Cells::At(0, 4095.9f) == Cell{ 0, 0 }, "first cell");
	check(Cells::At(4096, -0.5f) == Cell{ 1, -1 }, "just below zero is the cell before");
	check(Cells::At(-4096, -4096.5f) == Cell{ -1, -2 }, "negative edges");

	std::istringstream file{ "# comment\r\n\r\n"
							 "area 3C Long Canyon\r\n"
							 "cells 0,0 1,0 2,0 3,0\r\n"
							 "cells 4,0 5,0 6,0\n"
							 "area 0000003C Scattered\n"
							 "cells -10,-10 -4,-9 x,3 6,0\n"
							 "area zz Broken\n"
							 "cells 50,50\n"
							 "area 3C Empty\n"
							 "nonsense\n" };
	std::vector<std::string> wrong;
	const auto               areas = Cells::Read(file, wrong);
	check(areas.size() == 2, "areas without a world or cells are left out");
	check(wrong.size() == 3, "broken lines are reported");
	if (areas.size() == 2) {
		const auto& canyon = areas[0];
		const auto& scattered = areas[1];
		check(canyon.name == "Long Canyon" && canyon.world == 0x3C && canyon.cells.size() == 7, "a name may have spaces, and cells may take several lines");
		check(canyon.center == Cell{ 3, 0 } && canyon.size == 7, "the center is in the middle");
		check(scattered.center == Cell{ -4, -9 } && scattered.size == 21, "the center is always a listed cell, and the grid reaches all others");
		check(Cells::Find(areas, 0x3C, { 0, 0 }) == &canyon, "find by cell");
		check(Cells::Find(areas, 0x3C, { 6, 0 }) == &canyon, "the nearer center wins where lists overlap");
		check(!Cells::Find(areas, 0x3C, { 0, 1 }) && !Cells::Find(areas, 0x3D, { 0, 0 }), "nothing outside the lists or in another world");
	}
	std::istringstream one{ "area 3C One\ncells 2,2\n" };
	const auto         single = Cells::Read(one, wrong);
	check(single.size() == 1 && single[0].size == 5, "never below the game's smallest grid");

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
