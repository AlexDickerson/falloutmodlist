#include "Plan.h"
#include "Pose.h"

#include <cstdio>

int main()
{
	using Plan::Gun;
	int        failures = 0;
	const auto check = [&](bool a_ok, const char* a_what) {
		if (!a_ok) {
			std::printf("FAILED: %s\n", a_what);
			++failures;
		}
	};

	check(Plan::Choose(Gun::kSKS, 5.0f, 1)->from < Plan::Choose(Gun::kSKS, 5.0f, 5)->from, "more rounds are pushed further");
	check(!Plan::Choose(Gun::kSKS, 5.0f, 6) && !Plan::Choose(Gun::kSKS, 5.0f, 0), "six or more play the whole push");
	check(!Plan::Choose(Gun::kSKS, 3.08f, 2), "another magazine's animation is left alone");
	check(Plan::Choose(Gun::kWinchester, 3.367f, 3) && Plan::Choose(Gun::kWinchester, 3.367f, 4), "the 1895 loads twice");
	check(!Plan::Choose(Gun::kWinchester, 3.367f, 2), "or once");
	check(!Plan::Choose(Gun::kWinchester, 4.475f, 4), "a replaced file is left alone");

	// Plays one animation and returns how often it jumped.
	const auto play = [](Plan::Run& a_run, Gun a_gun, float a_duration, int a_missing) {
		int jumps = 0;
		for (float time = 0.0f; time < a_duration; time += 1.0f / 60) {
			if (const auto to = a_run.Update(a_gun, a_duration, a_missing, time, 1.0f / 60)) {
				++jumps;
				time = *to;
			}
		}
		return jumps;
	};
	Plan::Run run;
	check(play(run, Gun::kWinchester, 3.367f, 4) == 1, "one jump back, not over and over");
	check(play(run, Gun::kWinchester, 3.367f, 4) == 1, "and again at the next reload");
	check(play(run, Gun::kSKS, 5.0f, 2) == 1, "one jump ahead");
	check(!run.Update(Gun::kSKS, 5.0f, 2, 0.0f, 0.016f) && !run.Update(Gun::kSKS, 5.0f, 2, 3.4f, 0.016f), "not when met late");

	std::vector<Pose::Bone> pose(2);
	const std::vector<bool> rounds{ false, true };
	Pose::Carry             carry;
	pose[0].place[0] = 10.0f;
	pose[1].place[0] = 6.0f;
	carry.Apply(pose, rounds, false, 1.0f, true);
	pose[0].place[0] = 20.0f;
	pose[1].place[0] = 2.0f;
	carry.Apply(pose, rounds, true, 0.5f, true);
	check(pose[0].place[0] == 15.0f, "the body moves over");
	check(pose[1].place[0] == 6.0f, "a pushed round stays where it was");
	pose[0].place[0] = 20.0f;
	pose[1].place[0] = 1.0f;  // carried off with the clip
	carry.Apply(pose, rounds, true, 1.0f, true);
	check(pose[0].place[0] == 20.0f && pose[1].place[0] == 5.0f, "and then moves as the clip does");
	return failures;
}
