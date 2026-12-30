#include "Show.h"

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

	std::istringstream file{ "# comment\r\n\r\n"
							 "magazine|Rounds_A|Follower_A|338|2|2|WeaponExtra3|meshes/a.nif\r\n"
							 "follower|Rounds_A|0|1.5|12.5|-15.7\n"
							 "follower|Rounds_A|1|1.3|12|-15\n"
							 "follower|Rounds_A|2|0|0|0\n"
							 "magazine|Rounds_B|Follower_B|338|2|2|WeaponExtra3|meshes/b.nif\n"
							 "follower|Rounds_B|0|0|0|0\n"
							 "magazine|Rounds_A|Follower_A|338|2|2|WeaponExtra3|again\n"
							 "magazine|Rounds_C|Follower_C|40000|2|2|x|too many triangles\n"
							 "follower|Rounds_A|3|0|0|0\n"
							 "follower|Nothing|0|0|0|0\n"
							 "follower|Rounds_A|1|x|0|0\n"
							 "other line\n" };
	std::vector<std::string> wrong;
	const auto               magazines = Show::Read(file, wrong);
	check(magazines.size() == 1 && wrong.size() == 7, "good lines are read and broken ones reported");
	if (magazines.size() == 1) {
		const auto& a = magazines.front();
		check(a.rounds == "Rounds_A" && a.follower == "Follower_A" && a.triangles == 338 && a.positions == 2 && a.full == 2 &&
				  a.spare == "WeaponExtra3" && a.moves.size() == 3 && a.moves[0].degrees < -15.0f,
			"a magazine's values");
	}

	check(Show::Shown(30, 30, 36) == 30 && Show::Shown(29, 30, 36) == 29 && Show::Shown(0, 30, 36) == 0, "one round less for each shot");
	check(Show::Shown(45, 45, 36) == 36 && Show::Shown(40, 45, 36) == 31 && Show::Shown(5, 45, 36) == 0, "a magazine larger than its model");
	check(Show::Shown(-1, 30, 36) == 0 && Show::Shown(99, 30, 36) == 36, "never outside the model");

	const auto is = [](Show::Reload::Counts a_counts, int a_main, int a_spare) { return a_counts.main == a_main && a_counts.spare == a_spare; };
	Show::Reload reload;
	check(is(reload.Update(12, 30, 200, -1, false, false), 12, 12), "not reloading, both show what is loaded");
	check(is(reload.Update(12, 30, 200, -1, true, false), 12, 30), "the old one keeps its rounds, the new one is full");
	check(is(reload.Update(30, 30, 200, -1, true, false), 12, 30), "the gun is filled while the old one is still in sight");
	check(is(reload.Update(30, 30, 200, -1, true, true), 30, 30), "out of sight, the gun's own shows the new rounds");
	check(is(reload.Update(30, 30, 200, -1, true, false), 30, 30), "and keeps them when it comes back");
	check(is(reload.Update(30, 30, 200, -1, false, false), 30, 30), "after the reload");

	check(is(reload.Update(0, 30, 17, -1, true, false), 0, 17), "too few rounds carried");
	check(is(reload.Update(0, 30, 17, -1, true, true), 17, 17), "an empty reload, with the same magazine going out and coming in");

	reload.Reset();
	check(is(reload.Update(5, 30, 200, -1, true, false), 5, 30), "a new reload starts from what is loaded");
	check(is(reload.Update(22, 30, 200, -1, true, false), 5, 22), "a part-full spare shows its count once the gun has it");

	reload.Reset();
	check(is(reload.Update(3, 30, 200, 12, true, false), 3, 12), "a part-used spare comes in with its own count");
	check(is(reload.Update(3, 30, 200, 30, true, false), 3, 12), "which is asked for once, as the reload starts");
	check(is(reload.Update(12, 30, 200, -1, true, true), 12, 12), "and the gun's own shows it once out of sight");

	if (failures == 0) {
		std::printf("all passed\n");
	}
	return failures;
}
