// Runs the plugin's room finding on a navmesh: doorways <triangles, 9 numbers a line> <x> <y> <east> <north>, in meters.
// Prints the room where a player seen last at that place, moving that way, most likely is.
#include "Floor.h"

#include <cstdio>
#include <cstdlib>
#include <fstream>

int main(int, char** a_args)
{
	std::vector<Floor::Triangle> triangles;
	std::ifstream                file(a_args[1]);
	for (Floor::Triangle t; file >> t[0].x >> t[0].y >> t[0].z >> t[1].x >> t[1].y >> t[1].z >> t[2].x >> t[2].y >> t[2].z;) {
		triangles.push_back(t);
	}
	const auto       number = [&](int a_index) { return std::strtof(a_args[a_index], nullptr); };
	const Squad::Vec seen{ number(2), number(3) };
	const Floor      floor(triangles, { seen.x, seen.y, 0.0f });
	const auto       room = floor.GuessRoom(seen, { number(4), number(5) }, {});
	if (!room) {
		std::puts("no room");
		return 0;
	}
	std::printf("room %.1f %.1f, %.0f square meters\n", room->center.x, room->center.y, room->area);
	for (const auto& doorway : floor.DoorwaysTo(room->center)) {
		std::printf("doorway %.1f %.1f line up at %.1f %.1f and %.1f %.1f, watch from %.1f %.1f and %.1f %.1f\n", doorway.inside.x, doorway.inside.y,
			doorway.stacks[0].x, doorway.stacks[0].y, doorway.stacks[1].x, doorway.stacks[1].y, doorway.posts[0].x, doorway.posts[0].y,
			doorway.posts[1].x, doorway.posts[1].y);
	}
}
