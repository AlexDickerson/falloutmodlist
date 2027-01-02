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
							 "magazine|A|Follower_A|2|2|WeaponExtra3|meshes/a.nif\r\n"
							 "round|A|A_R01|1\n"
							 "round|A|A_R02|2\n"
							 "follower|A|0|1.5|12.5|-15.7\n"
							 "follower|A|1|1.3|12|-15\n"
							 "follower|A|2|0|0|0\n"
							 "magazine|B|Follower_B|2|2|WeaponExtra3|meshes/b.nif\n"
							 "round|B|B_R01|1\n"
							 "follower|B|0|0|0|0\n"
							 "magazine|A|Follower_A|2|2|WeaponExtra3|again\n"
							 "round|A|A_R03|3\n"
							 "round|Nothing|x|1\n"
							 "follower|A|3|0|0|0\n"
							 "follower|A|1|x|0|0\n"
							 "other line\n" };
	std::vector<std::string> wrong;
	const auto               magazines = Show::Read(file, wrong);
	check(magazines.size() == 1 && wrong.size() == 7, "good lines are read and broken ones reported");
	if (magazines.size() == 1) {
		const auto& a = magazines.front();
		check(a.name == "A" && a.follower == "Follower_A" && a.positions == 2 && a.full == 2 && a.spare == "WeaponExtra3" &&
				  a.rounds.size() == 2 && a.rounds[1].shape == "A_R02" && a.rounds[1].first == 2 && a.moves.size() == 3 && a.moves[0].degrees < -15.0f,
			"a magazine's values");
	}

	check(Show::Shown(30, 30, 36) == 30 && Show::Shown(29, 30, 36) == 29 && Show::Shown(0, 30, 36) == 0, "one round less for each shot");
	check(Show::Shown(45, 45, 36) == 36 && Show::Shown(40, 45, 36) == 31 && Show::Shown(5, 45, 36) == 0, "a magazine larger than its model");
	check(Show::Shown(-1, 30, 36) == 0 && Show::Shown(99, 30, 36) == 36, "never outside the model");

	Show::Magazine even;
	even.positions = 36;
	even.full = 30;
	check(Show::Shown(12, 30, even) == 12, "exact without the even line");
	even.drainFrom = 14;
	check(Show::Shown(30, 30, even) == 30 && Show::Shown(0, 30, even) == 0 && Show::Shown(1, 30, even) == 14 && Show::Shown(15, 30, even) == 22,
		"even: full fills the window, one round shows, none shows nothing");
	check(Show::Shown(45, 45, even) == 30 && Show::Shown(1, 45, even) == 14 && Show::Shown(99, 30, even) == 30, "even, any capacity");
	std::istringstream drained{ "magazine|A|F|1|1|S|m\nround|A|R|1\nfollower|A|0|0|0|0\nfollower|A|1|0|0|0\neven|A|1\neven|B|1\n" };
	std::vector<std::string> left;
	const auto               one = Show::Read(drained, left);
	check(one.size() == 1 && one[0].drainFrom == 1 && left.size() == 1, "the even line");

	std::istringstream sprung{ "magazine|A|F|1|1|S|m\nround|A|R|1\nround|A|S00|0|0\nround|A|S01|1|1\nround|A|bad|1|0\nfollower|A|0|0|0|0\nfollower|A|1|0|0|0\n" };
	std::vector<std::string> bad;
	const auto               springs = Show::Read(sprung, bad);
	check(springs.size() == 1 && bad.size() == 1 && springs[0].rounds.size() == 3, "shapes that show for a span of counts");
	if (springs.size() == 1) {
		const auto& shapes = springs[0].rounds;
		check(!shapes[0].Shows(0) && shapes[0].Shows(1) && shapes[1].Shows(0) && !shapes[1].Shows(1) && shapes[2].Shows(1) && !shapes[2].Shows(0),
			"a round from its count up, a spring at its own");
	}

	const auto is = [](Show::Reload::Counts a_counts, int a_main, int a_spare) { return a_counts.main == a_main && a_counts.spare == a_spare; };
	Show::Reload reload;
	// loaded, carried, reloading, magazine out of sight; a 30 round magazine of ammo 1 unless said otherwise
	const auto at = [&](int a_loaded, int a_carried, bool a_reloading, bool a_away, int a_next = -1, std::uint32_t a_ammo = 1) {
		return reload.Update({ a_loaded, 30, a_carried, a_ammo, a_reloading, a_away }, a_next, 0.1f);
	};
	check(is(at(12, 200, false, false), 12, 12), "not reloading, both show what is loaded");
	check(is(at(12, 200, true, false), 12, 30), "the old one keeps its rounds, the new one is full");
	check(is(at(30, 200, true, false), 12, 30), "the gun is filled while the old one is still in sight");
	check(is(at(30, 200, true, true), 30, 30), "out of sight, the gun's own shows the new rounds");
	check(is(at(30, 200, true, false), 30, 30), "and keeps them when it comes back");
	check(is(at(30, 200, false, false), 30, 30), "after the reload");

	check(is(at(0, 17, true, false), 0, 17), "too few rounds carried");
	check(is(at(0, 17, true, true), 17, 17), "an empty reload, with the same magazine going out and coming in");

	// A part-used spare, and Magazines answering for the reload after once it has swapped.
	reload.Reset();
	check(reload.Asks(3) && is(at(3, 200, true, false, 12), 3, 12) && !reload.Asks(3), "a part-used spare comes in with its own count");
	check(is(at(3, 200, true, false, 30), 3, 12), "only the first answer counts");
	check(is(at(12, 200, true, false, 30), 3, 12), "also once the gun is filled");
	check(is(at(12, 200, true, true, 30), 12, 12), "and the gun's own shows it once out of sight");
	check(is(at(12, 200, false, false), 12, 12), "after it");

	// Magazines has no answer at first and is asked again.
	reload.Reset();
	check(reload.Asks(3) && is(at(3, 200, true, false, -1), 3, 30), "no answer yet: the new one shows full");
	check(reload.Asks(3) && is(at(3, 200, true, false, 12), 3, 12) && !reload.Asks(3), "the later answer is taken");
	reload.Reset();
	at(3, 200, true, false, -1);
	at(30, 200, true, false, -1);
	check(!reload.Asks(30), "not asked once the gun is filled");
	reload.Reset();
	at(12, 200, false, false);

	// A change of ammo: the gun reads empty before the reload starts, and the ammo in hand is the new one.
	check(is(at(0, 90, false, false, -1, 2), 12, 12), "the outgoing magazine doesn't look empty");
	check(is(at(0, 90, true, false, 20, 2), 12, 20), "it keeps its rounds as the reload starts");
	check(is(at(20, 90, true, false, -1, 2), 12, 20), "until it is out of sight");
	check(is(at(20, 90, true, true, -1, 2), 20, 20), "then the new ammo's magazine shows");
	check(is(at(20, 90, false, false, -1, 2), 20, 20), "after the change");

	// A change that no reload follows.
	check(is(at(0, 90, false, false, -1, 1), 20, 20), "waiting for the reload");
	for (int i = 0; i < 40; ++i) {
		at(0, 90, false, false, -1, 1);
	}
	check(is(at(0, 90, false, false, -1, 1), 0, 0), "an empty gun in the end");

	if (failures == 0) {
		std::printf("all passed\n");
	}
	return failures;
}
