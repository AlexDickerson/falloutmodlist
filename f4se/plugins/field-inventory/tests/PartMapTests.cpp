#include "PartMap.h"

#include <cstdio>

int PartMapTests()
{
	int        failures = 0;
	const auto check = [&](bool a_ok, const char* a_what) {
		if (!a_ok) {
			std::printf("FAILED: %s\n", a_what);
			++failures;
		}
	};
	const auto square = [](PartMap& a_map, float a_left, float a_top, float a_right, float a_bottom, float a_depth, std::uint8_t a_part) {
		a_map.Add({ a_left, a_top, a_depth }, { a_right, a_top, a_depth }, { a_right, a_bottom, a_depth }, a_part);
		a_map.Add({ a_left, a_top, a_depth }, { a_left, a_bottom, a_depth }, { a_right, a_bottom, a_depth }, a_part);  // the other way around
	};

	PartMap map{ 8, 4 };
	check(map.Runs() == "32,0", "an empty map");
	square(map, 1, 1, 6, 3, 10, 1);
	square(map, 4, 0, 7, 2, 5, 2);   // in front
	square(map, 0, 2, 3, 4, 20, 3);  // behind
	check(map.At(1, 1) == 1 && map.At(3, 2) == 1 && map.At(4, 2) == 1, "the first part");
	check(map.At(4, 1) == 2 && map.At(6, 0) == 2 && map.At(7, 0) == 0, "what is in front shows");
	check(map.At(1, 2) == 1 && map.At(0, 2) == 3 && map.At(1, 3) == 3, "what is behind doesn't");
	check(map.Runs() == "4,0,3,2,2,0,3,1,3,2,1,0,1,3,5,1,2,0,3,3,5,0", "the runs");

	PartMap slope{ 4, 1 };
	slope.Add({ 0, 0, 1 }, { 4, 0, 9 }, { 0, 4, 1 }, 1);
	slope.Add({ 0, 0, 5 }, { 4, 0, 5 }, { 0, 4, 5 }, 2);
	check(slope.At(0, 0) == 1 && slope.At(3, 0) == 2, "a slanted one goes behind a level one");

	PartMap edge{ 2, 2 };
	square(edge, -100, -100, 100, 100, 1, 1);
	check(edge.Runs() == "4,1", "larger than the map");
	edge.Add({ 0, 0, 0 }, { 2, 0, 1 }, { 0, 2, 1 }, 2);
	edge.Add({ 0, 0, .5f }, { 1, 1, .5f }, { 2, 2, .5f }, 2);
	check(edge.Runs() == "4,1", "behind the camera, or without an area");
	return failures;
}
