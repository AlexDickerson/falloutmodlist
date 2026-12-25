#include "Plan.h"

#include <cstdio>

namespace
{
	int failures = 0;

	void Check(bool a_passed, const char* a_what)
	{
		if (!a_passed) {
			std::printf("FAILED: %s\n", a_what);
			++failures;
		}
	}

	bool Rejected(const char* a_text)
	{
		try {
			Plan::Parse(a_text);
			return false;
		} catch (const std::runtime_error&) {
			return true;
		}
	}

	struct FakeWorld : Plan::World
	{
		Plan::Point              player;
		std::optional<float>     heading;
		bool                     combat{ false };
		std::vector<std::string> log;

		Plan::Point PlayerPosition() override { return player; }
		void        PutPlayer(const Plan::Point& a_place, std::optional<float> a_heading) override
		{
			player = a_place;
			heading = a_heading;
		}
		void HidePlayer() override { log.push_back("hidden"); }
		void MakeNoise(std::int32_t a_level) override { log.push_back("bang " + std::to_string(a_level)); }
		void RunCommand(const std::string& a_command) override { log.push_back(a_command); }
		bool InCombat(std::uint32_t) override { return combat; }
		void Note(const std::string&) override {}
	};

	constexpr auto PLAN = "# a comment\r\n"
						  "course Test.esp 800 384 1280 0 coc TestCell\r\n"
						  "quiet StartUp.esp 1ED3\n"
						  "run first 824 805 80E\n"
						  "  console {805}.removeallitems\n"
						  "  place 100 0 0 90\n"
						  "  move 300 0 0 100\n"
						  "  until 805 5\n"
						  "  noise 100\n"
						  "  wait 2.5\n"
						  "  vanish\n"
						  "run second 826 80F 818\n";
}

int main()
{
	const auto suite = Plan::Parse(PLAN);
	Check(suite.plugin == "Test.esp" && suite.cell == 0x800 && suite.arrival.y == 1280.0f && suite.travel == "coc TestCell", "course");
	Check(suite.quiet.size() == 1 && suite.quiet[0].plugin == "StartUp.esp" && suite.quiet[0].id == 0x1ED3, "quests to keep quiet");
	Check(suite.runs.size() == 2 && suite.runs[0].steps.size() == 7, "runs and steps");
	Check(suite.runs[0].button == 0x824 && suite.runs[0].lastEnemy == 0x80E, "IDs are hexadecimal");

	Check(Rejected(""), "an empty plan");
	Check(Rejected("run a 1 2 3\n"), "no course");
	{
		const auto visit = Plan::Parse("visit coc DebugRange\nquiet Q.esp 800\n");
		Check(visit.visit && visit.travel == "coc DebugRange" && visit.quiet.size() == 1, "a visit");
	}
	Check(Rejected("visit coc A\ncourse P.esp 800 0 0 0 coc B\n"), "a visit with a course");
	Check(Rejected("visit\n"), "a visit to nowhere");
	const std::string course = "course T.esp 800 0 0 0 coc T\n";
	Check(Rejected((course + "wait 3\n").c_str()), "a step before a run");
	Check(Rejected((course + "run a 1 2 3\nwait soon\n").c_str()), "a word for a number");
	Check(Rejected((course + "run a 1 2 3\nwait 3 4\n").c_str()), "too many numbers");
	Check(Rejected((course + "run a 1 2 3\nplace 1 2 3\n").c_str()), "too few numbers");
	Check(Rejected((course + "run a 1 2 3\njump\n").c_str()), "an unknown step");

	Check(Plan::FillIds("{805}.moveto {80e}", [](std::uint32_t a_id) { return 0xFE001000 + a_id; }) == "FE001805.moveto FE00180E", "IDs in commands");
	Check(Plan::FillIds("tgm", [](std::uint32_t a_id) { return a_id; }) == "tgm", "a command without IDs");

	using namespace std::chrono_literals;
	Check(Plan::IsFresh(0s) && Plan::IsFresh(20s), "a plan that is being renewed");
	Check(!Plan::IsFresh(61s) && !Plan::IsFresh(24h), "a plan left over");
	Check(!Plan::IsFresh(-1min), "a plan from the future");

	using State = Plan::Player::State;
	{
		FakeWorld    world;
		Plan::Player player(suite.runs[0].steps, 10.0f);
		Check(player.Tick(world, 10.0f) == State::kRunning && world.log.size() == 1 && world.player.x == 100.0f, "starts with what takes no time");
		player.Tick(world, 11.0f);
		Check(world.player.x == 200.0f && world.heading == 90.0f, "slides east, facing where it goes");
		player.Tick(world, 12.5f);
		Check(world.player.x == 300.0f && world.log.size() == 1, "stops at the end and waits for the enemy");
		world.combat = true;
		player.Tick(world, 13.0f);
		Check(world.log.back() == "bang 100", "goes on once the enemy fights");
		player.Tick(world, 15.4f);
		Check(world.log.back() == "bang 100", "waits");
		Check(player.Tick(world, 15.5f) == State::kDone && world.log.back() == "hidden", "ends");
	}
	{
		FakeWorld    world;
		Plan::Player player(suite.runs[0].steps, 0.0f);
		player.Tick(world, 0.0f);
		player.Tick(world, 2.0f);
		Check(player.Tick(world, 7.0f) == State::kRunning, "still waiting for the enemy");
		Check(player.Tick(world, 7.1f) == State::kInvalid && player.Tick(world, 8.0f) == State::kInvalid, "gives up on the enemy");
		Check(world.log.size() == 1, "and does nothing after that");
	}

	if (failures == 0) {
		std::printf("all passed\n");
	}
	return failures == 0 ? 0 : 1;
}
