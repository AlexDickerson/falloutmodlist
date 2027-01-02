#include "Explored.h"

#include <cstdio>

int ExploredTests()
{
	using namespace Explored;

	int        failures = 0;
	const auto check = [&](bool a_ok, const char* a_what) {
		if (!a_ok) {
			std::printf("FAILED: %s\n", a_what);
			++failures;
		}
	};

	Trail trail;
	check(Walk(trail, { 0, 0, 0 }) && !Walk(trail, { 50, 0, 0 }) && Walk(trail, { 120, 0, 0 }) && trail.size() == 2, "one spot per step");
	check(Distance(Unpack(Pack({ -40000, 1234, 9000 })), Point{ -40000, 1234, 9000 }) < 4, "large buildings fit");

	// A corridor of squares, 200 wide, each cut in two: faces 2n and 2n + 1.
	const auto corridor = [](int a_squares, float a_y, float a_z) {
		std::vector<Face> faces;
		for (int i = 0; i < a_squares; ++i) {
			const auto  x = i * 200.0F;
			const Point a{ x, a_y, a_z }, b{ x + 200, a_y, a_z }, c{ x + 200, a_y + 200, a_z }, d{ x, a_y + 200, a_z };
			faces.push_back({ { a, b, c }, { -1, i + 1 < a_squares ? 2 * i + 3 : -1, 2 * i + 1 } });
			faces.push_back({ { a, c, d }, { 2 * i, -1, i > 0 ? 2 * i - 2 : -1 } });
		}
		return faces;
	};
	auto        faces = corridor(20, 0, 0);
	const Trail start{ Pack({ 100, 100, 0 }) };

	check(Closest(faces, { 150, 50, 10 }, NEAR) == 0 && Closest(faces, { 50, 150, 60 }, NEAR) == 1, "the face you stand on");
	check(Closest(faces, { 150, -50, 0 }, NEAR) == 0 && Closest(faces, { 150, -500, 0 }, NEAR) == -1, "next to the floor");

	auto seen = Seen(faces, start);
	check(seen[0] && seen[1] && seen[4] && seen[6] && !seen[12] && !seen[39], "as far as you can walk");
	check(Seen(faces, {}) == std::vector<bool>(faces.size()), "nothing without a trail");
	check(Seen({}, start).empty(), "nothing without a floor");

	auto both = start;
	both.push_back(Pack({ 3900, 100, 0 }));
	seen = Seen(faces, both);
	check(seen[0] && seen[39] && !seen[20], "both ends");

	faces[4].shut = faces[5].shut = true;
	seen = Seen(faces, start);
	check(seen[3] && seen[5] && !seen[6] && !seen[7], "a closed door ends it");
	faces[5].shut = false;
	seen = Seen(faces, { Pack({ 550, 50, 0 }) });
	check(seen[0] && seen[8], "standing in the door");

	// The same floor again, behind a wall and one level up.
	faces = corridor(5, 0, 0);
	for (const auto& [y, z] : { std::pair{ 220.0F, 0.0F }, std::pair{ 0.0F, 250.0F } }) {
		for (auto face : corridor(5, y, z)) {
			const auto from = y > 0 ? 10 : 20;
			for (auto& next : face.next) {
				next = next < 0 ? -1 : next + from;
			}
			faces.push_back(face);
		}
	}
	seen = Seen(faces, start);
	check(seen[0] && !seen[10] && !seen[20], "not through walls or ceilings");
	seen = Seen(faces, { Pack({ 100, 100, 250 }) });
	check(!seen[0] && !seen[10] && seen[20], "upstairs only");
	return failures;
}
