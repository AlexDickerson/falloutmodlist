#include "Plan.h"
#include "Pose.h"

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

	check(Plan::Again(0) == 0 && Plan::Again(1) == 0 && Plan::Again(2) == 0, "one or two missing load once");
	check(Plan::Again(3) == 1 && Plan::Again(4) == 1 && Plan::Again(5) == 2, "two more for every two more");
	check(Plan::Again(7) == 3 && Plan::Again(8) == 3, "up to a magazine of eight");
	check(Plan::Find(3.367f) && !Plan::Find(3.333f) && !Plan::Find(3.5f) && !Plan::Find(2.433f), "only the standard magazine");
	check(!Plan::Find(4.475f), "a replaced file is left alone");

	// Plays one animation and returns how often it jumped.
	const auto play = [](Plan::Run& a_run, float a_duration, int a_missing) {
		for (float time = 0.0f; time < a_duration; time += 1.0f / 60) {
			if (const auto to = a_run.Update(a_duration, a_missing, time, 1.0f / 60)) {
				time = *to;
			}
		}
		return a_run.Jumps();
	};
	Plan::Run run;
	check(play(run, 3.367f, 8) == 3, "three jumps back for eight missing");
	check(play(run, 3.367f, 4) == 1, "counted anew at the next reload");
	check(play(run, 3.367f, 2) == 0, "and none for two");
	Plan::Run late;
	check(!late.Update(3.367f, 8, 2.5f, 0.016f) && !late.Update(3.367f, 8, 2.6f, 0.016f), "not when met late");

	std::vector<Pose::Bone> pose(2);
	const std::vector<bool> rounds{ false, true };
	Pose::Carry             carry;
	const auto              frame = [&](float a_body, float a_round, int a_jumps, float a_weight) {
		pose[0].place[0] = a_body;
		pose[1].place[0] = a_round;
		carry.Apply(pose, rounds, a_jumps, a_weight);
	};
	frame(10.0f, 6.0f, 0, 1.0f);
	frame(20.0f, 2.0f, 1, 0.5f);
	check(pose[0].place[0] == 15.0f && pose[1].place[0] == 2.0f, "the body moves over, the rounds jump");
	frame(30.0f, 2.0f, 1, 1.0f);
	frame(50.0f, 1.0f, 2, 0.5f);
	check(pose[0].place[0] == 40.0f, "and at a second jump, from where it was just before");
	return failures;
}
