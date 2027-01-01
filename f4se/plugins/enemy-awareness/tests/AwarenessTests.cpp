#include "Awareness.h"
#include "Floor.h"
#include "Search.h"

#include <cstdio>
#include <ranges>
#include <set>

int main()
{
	int        failures = 0;
	const auto check = [&](bool a_ok, const char* a_what) {
		if (!a_ok) {
			std::printf("FAILED: %s\n", a_what);
			++failures;
		}
	};

	{
		std::minstd_rand random{ 42 };
		const auto initial = random;
		std::optional<Squad::Trial> draw;
		check(!Squad::Trial::Select(draw, false, false, random) && !draw && random == initial, "normal play consumes no trial draws");
		const auto trial = Squad::Trial::Select(draw, false, true, random);
		auto expected = initial;
		std::bernoulli_distribution coin;
		const Squad::Trial choices{ coin(expected), coin(expected), coin(expected) };
		check(trial && trial->keepsOff == choices.keepsOff && trial->offWall == choices.offWall && trial->straight == choices.straight &&
		      random == expected, "normal speed trial draws three choices");
		check(Squad::Trial::Select(draw, true, true, random) == trial && random == expected, "same fight keeps its choices");
		check(!Squad::Trial::Select(draw, false, false, random), "switching off ignores the cached choices");
		draw.reset();
		check(Squad::Trial::Select(draw, true, false, random) && random != expected, "fixed step still draws without the switch");
	}

	using Source = Awareness::Source;
	const Awareness::Report spotter{ 1, 100, 0xA, { 0, 0, 0 } };
	const Awareness::Report nearby{ 2, 100, 0xB, { 1000, 0, 0 } };
	const Awareness::Report farAway{ 3, 100, 0xC, { 5000, 0, 0 } };
	const Awareness::Report otherGroup{ 4, 200, 0xD, { 100, 0, 0 } };
	const Point             seenAt{ 0, 2000, 0 };
	const Point             hidden{ 0, 2100, 0 };
	const Point             gone{ 0, 4000, 0 };

	const auto all = [&](Awareness& a_awareness, bool a_spotted, const Point& a_player, float a_now) {
		a_awareness.Look(spotter, a_spotted, a_player, a_now);
		for (const auto& enemy : { nearby, farAway, otherGroup }) {
			a_awareness.Look(enemy, false, a_player, a_now);
		}
	};

	{
		Awareness awareness;
		check(awareness.Look(spotter, true, seenAt, 10), "reports the start of following");
		check(!awareness.Look(spotter, true, seenAt, 10.5f), "reports it once");
		check(awareness.IsFollowing(1, hidden, 12), "follows for a moment through walls");
		check(!awareness.IsFollowing(1, hidden, 13), "and then stops");
		check(!awareness.IsFollowing(1, gone, 11), "stops at once when the player is too far from there");
		check(!awareness.Look(spotter, false, hidden, 12), "still following");
		check(awareness.Look(spotter, false, gone, 14), "reports the end of following");
		check(awareness.BeliefOf(1)->position == hidden, "keeps the last place it knew");
		check(!awareness.BeliefOf(9) && !awareness.Knows(9), "nothing about strangers");
	}

	{
		Awareness awareness;
		all(awareness, true, seenAt, 10);
		check(!awareness.BeliefOf(2), "allies learn nothing by themselves");
		check(awareness.AllyInTheKnow(2) == spotter.position, "an ally without a clue looks to the spotter");
		check(!awareness.AllyInTheKnow(4), "another group doesn't");
		check(awareness.TakeShouts(11).empty(), "no shout before the delay");
		all(awareness, false, gone, 11.4f);
		const auto shouts = awareness.TakeShouts(11.6f);
		check(shouts.size() == 1 && shouts[0].formID == 0xA, "shouts after the delay, even if the player got away");
		const auto told = awareness.Tell(shouts[0].enemy, 11.6f);
		check(told.size() == 1 && told[0] == 0xB, "only the group within earshot hears it");
		check(awareness.BeliefOf(2)->position == seenAt && awareness.BeliefOf(2)->source == Source::kTold, "learns where the player was, not is");
		check(!awareness.IsFollowing(2, seenAt, 11.6f), "being told doesn't reveal the player");
		check(awareness.TakeShouts(30).empty(), "no repeats after losing the player");
		check(awareness.Tell(1, 30).empty(), "old news isn't news");
	}

	{
		Awareness awareness;
		all(awareness, true, seenAt, 10);
		check(awareness.TakeShouts(12).size() == 1, "first shout");
		all(awareness, true, hidden, 14);
		all(awareness, true, hidden, 16);
		check(awareness.TakeShouts(16).empty() && awareness.TakeShouts(17).size() == 1, "repeats while following");
		all(awareness, false, gone, 20);
		check(awareness.TakeShouts(23).empty(), "a repeat is dropped once the player is lost");
	}

	{
		Awareness awareness;
		all(awareness, true, seenAt, 10);
		awareness.Forget(1);
		check(awareness.TakeShouts(12).empty() && !awareness.BeliefOf(2), "a spotter killed before the shout tells nobody");
	}

	{
		Awareness awareness;
		awareness.Hear(nearby, { 1, 2, 3 }, 5, { 1, 2, 3 });
		check(awareness.BeliefOf(2)->source == Source::kNoise && !awareness.IsFollowing(2, { 1, 2, 3 }, 5), "a noise gives a place only");
		check(!awareness.LastSeen(seenAt, 6), "a noise isn't a sighting");
		awareness.Look(nearby, true, seenAt, 7);
		awareness.Hear(nearby, { 1, 2, 3 }, 7, { 1, 2, 3 });
		check(awareness.BeliefOf(2)->position == seenAt, "a noise doesn't distract from the player in sight");
	}

	{
		Awareness awareness;
		check(!awareness.LastSeen(seenAt, 0), "nobody has seen the player");
		all(awareness, true, seenAt, 10);
		check(!awareness.LastSeen(seenAt, 11), "no marker while followed");
		check(awareness.LastSeen(gone, 11) == seenAt, "marker where the player was last seen");
		awareness.ForgetIdle(20);
		check(awareness.LastSeen(gone, 20).has_value(), "still there while they search");
		awareness.ForgetIdle(30);
		check(!awareness.LastSeen(gone, 30), "gone when the fight is over");
		awareness.Look(spotter, true, seenAt, 40);
		awareness.Look({ 1, 300, 0xA, {} }, false, gone, 41);
		check(!awareness.BeliefOf(1), "a new group is a new fight");
	}

	{
		Awareness awareness;
		awareness.Look(spotter, true, seenAt, 10);
		awareness.Tell(1, 11.5f);
		awareness.Look(nearby, false, gone, 13);
		check(awareness.BeliefOf(2) && awareness.BeliefOf(2)->position == seenAt, "a shout tells those it brings into the fight");
		check(!awareness.IsFollowing(2, seenAt, 13), "but doesn't reveal the player to them");
		awareness.Look(farAway, false, gone, 13);
		check(!awareness.BeliefOf(3), "too far away to hear it");
		awareness.Look(otherGroup, false, gone, 13);
		check(!awareness.BeliefOf(4), "another group doesn't listen");
		awareness.Look({ 5, 100, 0xE, {} }, false, gone, 20);
		check(!awareness.BeliefOf(5), "too late to hear it");
	}

	{
		// A group in one street saw the player, the one two streets away only hears a shot.
		Awareness awareness;
		awareness.Look({ 1, 100, 0xA, {} }, true, { 0, 0, 0 }, 10);
		awareness.Look({ 2, 200, 0xB, {} }, false, { 0, 0, 0 }, 10);
		awareness.Hear({ 2, 200, 0xB, {} }, { 50, 0, 0 }, 12, { 0, 0, 0 });
		check(awareness.GroupsInTheKnow(20, 90) == std::vector<Awareness::Key>{ 100 }, "a noise isn't a sighting, and other groups don't count");
		check(awareness.GroupsInTheKnow(20, 90, { 200, 100 }) == std::vector<Awareness::Key>{ 200, 100 }, "a searching witness uses only one hook slot");
		check(awareness.GroupsInTheKnow(20, 90, { 200 }) == std::vector<Awareness::Key>{ 200, 100 }, "keep searchers ahead of other witnesses");
		check(awareness.GroupsInTheKnow(101, 90).empty(), "until the time is up");
		awareness.Look({ 3, 100, 0xC, {} }, false, { 9000, 0, 0 }, 11);
		awareness.Look({ 1, 100, 0xA, {} }, true, { 0, 0, 0 }, 12);
		awareness.Tell(1, 12);
		awareness.Look({ 3, 100, 0xC, {} }, false, { 9000, 0, 0 }, 24);
		awareness.ForgetIdle(30);
		check(!awareness.Knows(1) && awareness.GroupsInTheKnow(30, 90) == std::vector<Awareness::Key>{ 100 }, "friends who heard the shout still know after the witness is gone");
		awareness.ForgetIdle(50);
		check(awareness.GroupsInTheKnow(50, 90).empty(), "and nobody does when all who knew are gone");
	}

	{
		Search search;
		search.seconds = 60;
		check(!search.IsActive(5.0f), "nobody looks for a player who was never detected");
		search.Look(9, true, 5.0f);
		check(search.IsActive(5.0f) && search.IsActive(5.0f + search.seconds) && !search.IsActive(6.0f + search.seconds), "a glimpse counts for the whole search");
		search.Clear();
		check(!search.Look(1, false, 5), "nothing to search for before the player was detected");
		check(!search.Look(1, true, 10) && !search.Look(1, false, 20), "the game starts the search by itself");
		check(search.Look(1, false, 25.5f) && !search.Look(1, false, 26), "then sends them back once");
		check(!search.Look(2, false, 26), "only the group that lost the player");
		check(search.Look(1, false, 41), "and again later");
		check(!search.Look(1, true, 45) && !search.Look(1, false, 57) && search.Look(1, false, 61), "a new detection starts over");
		check(!search.Look(1, false, 106) && !search.Look(1, false, 107), "until the time is up");
		search.seconds = 0;
		search.Look(3, true, 200);
		check(!search.Look(3, false, 216), "never when it is off");
	}

	{
		Awareness awareness;
		awareness.Look(spotter, true, { 0, 0, 0 }, 10);
		awareness.Look(spotter, true, { 100, 0, 0 }, 11);
		check(awareness.BeliefOf(1)->heading == Point{ 100, 0, 0 }, "remembers which way the player went");
		awareness.Suspect(1, gone);
		check(awareness.BeliefOf(1)->source == Source::kDetected, "no guessing about a player in sight");
		awareness.Look(spotter, false, gone, 20);
		awareness.Suspect(1, gone);
		check(awareness.BeliefOf(1)->source == Source::kGuess && awareness.LastSeen(seenAt, 20) == Point{ 100, 0, 0 },
			"a guess isn't a sighting, and doesn't make them forget the last one");
		check(awareness.Members()[0].sighting.position == Point{ 100, 0, 0 } && awareness.Members()[0].sighting.time == 11, "the squad plans from it");
		awareness.Look(nearby, true, seenAt, 21);
		awareness.Tell(2, 21);
		check(awareness.BeliefOf(1)->position == seenAt, "news replaces a guess");
	}

	{
		// Two rooms, 8 m each way, side by side in a yard. A doorway 1.2 m wide joins them, and one leads out to the yard.
		std::vector<Floor::Triangle> triangles;
		const auto                   floor = [&](float a_x0, float a_y0, float a_x1, float a_y1, float a_z = 0) {
			triangles.push_back({ { { a_x0, a_y0, a_z }, { a_x1, a_y0, a_z }, { a_x1, a_y1, a_z } } });
			triangles.push_back({ { { a_x0, a_y0, a_z }, { a_x1, a_y1, a_z }, { a_x0, a_y1, a_z } } });
		};
		floor(0, 0, 8, 8);
		floor(9, 0, 17, 8);
		floor(8, 3.4f, 9, 4.6f);
		floor(3.4f, -1, 4.6f, 0);
		floor(-20, -20, 40, -1);
		floor(0, 0, 17, 8, 5);  // another storey, out of reach
		const Floor house(triangles, { 4, 4, 0 });
		check(house.IsValid() && house.RoomAt({ 4, 4 }).id != house.RoomAt({ 13, 4 }).id, "two rooms");
		check(std::abs(house.RoomAt({ 4, 4 }).area - 64) < 8 && std::abs(house.Height({ 4, 4 })) < 0.01f, "the size and storey of a room");
		check(house.DoorwaysTo({ 4, 4 }).size() == 2 && house.DoorwaysTo({ 13, 4 }).size() == 1, "every doorway of a room");
		for (const auto& doorway : house.DoorwaysTo({ 4, 4 })) {
			const int room = house.RoomAt({ 4, 4 }).id;
			check(house.RoomAt(doorway.inside).id == room, "one step inside");
			check(house.RoomAt(doorway.goals[0]).id == room && house.RoomAt(doorway.goals[1]).id == room, "and farther in");
			std::vector<Squad::Vec> tried{ doorway.goals[0] };
			for (int i = 0; i < 3; ++i) {
				const auto next = house.Another(tried);
				check(house.RoomAt(next).id == room && std::ranges::none_of(tried, [&](const auto& a_at) { return std::hypot(a_at.x - next.x, a_at.y - next.y) < 0.7f; }), "another place each time");
				tried.push_back(next);
			}
			auto moved = doorway;
			const Squad::Vec closer{ doorway.middle.x - doorway.out.x * 3.2f, doorway.middle.y - doorway.out.y * 3.2f };
			house.PlaceGoals(moved, closer);
			for (const auto& goal : moved.goals) {
				check(house.RoomAt(goal).id == room && std::hypot(goal.x - closer.x, goal.y - closer.y) >= 1.0f, "off a player who moved to where they were headed");
			}
			for (const auto& place : { doorway.stacks[0], doorway.stacks[1], doorway.posts[0], doorway.posts[1] }) {
				check(house.RoomAt(place).id != room, "waiting outside");
			}
		}
		const auto guess = house.GuessRoom({ 4, -3 }, { 0, 1 }, {});
		check(guess && guess->id == house.RoomAt({ 4, 4 }).id, "the player ran into the nearer room");
		check(!house.GuessRoom({ 4, -3 }, { 0, -1 }, {}), "but not when they ran the other way");
		const auto other = house.GuessRoom({ 4, -3 }, { 0, 1 }, { { 2, 2 } });
		check(other && other->id == house.RoomAt({ 13, 4 }).id, "nor to where a friend is");
		check(!house.GuessRoom({ -18, -18 }, { 0, 0 }, {}), "nor a room far from where they were lost");
		check(!Floor({}, { 0, 0, 0 }).IsValid(), "no floor at all");

		// The whole plan, with four who do as they are told. IDs of forms from light plugins are negative as an int.
		const Squad::Vec            player{ 4, 4 };
		std::vector<Squad::Soldier> squad{ { static_cast<int>(0xFE1C3805), { 12, 4 } }, { static_cast<int>(0xFE1C3806), { 14, 4 } },
			{ 7, { 4, -8 } }, { 8, { 6, -8 } } };
		Squad::Siege siege(house, 1);
		siege.settings.grenades = false;
		const int             inside = house.RoomAt(player).id;
		std::map<int, float> entered;
		for (float now = 0; now < 60 && entered.size() < squad.size(); now += 0.25f) {
			const auto orders = siege.Think(squad, player, now);
			for (auto& soldier : squad) {
				const auto& order = orders.at(soldier.id);
				check(order.job != Squad::Job::kFree, "everyone has a job");
				check(order.job == Squad::Job::kEnter || house.RoomAt(order.place).id != inside, "nobody waits inside");
				const float left = std::hypot(order.place.x - soldier.at.x, order.place.y - soldier.at.y);
				const float step = std::min(1.0f, 0.75f / std::max(left, 0.01f));
				soldier.at = { soldier.at.x + (order.place.x - soldier.at.x) * step, soldier.at.y + (order.place.y - soldier.at.y) * step };
				if (order.job == Squad::Job::kEnter && house.RoomAt(soldier.at).id == inside) {
					entered.try_emplace(soldier.id, now);
				}
			}
		}
		check(entered.size() == squad.size() && siege.pushedAt.size() == 1, "all go in, in one push");
		check(std::ranges::max(entered | std::views::values) - std::ranges::min(entered | std::views::values) < 3, "and together");
	}

	{
		// A corridor opens onto a yard, and so does the room beside it. The player shot from the yard, straight down the corridor.
		std::vector<Floor::Triangle> triangles;
		const auto                   floor = [&](float a_x0, float a_y0, float a_x1, float a_y1) {
			triangles.push_back({ { { a_x0, a_y0, 0 }, { a_x1, a_y0, 0 }, { a_x1, a_y1, 0 } } });
			triangles.push_back({ { { a_x0, a_y0, 0 }, { a_x1, a_y1, 0 }, { a_x0, a_y1, 0 } } });
		};
		floor(-20, -20, 0, 20);
		floor(0, -1.5f, 20, 1.5f);
		floor(4, -12, 16, -2.5f);
		floor(9.4f, -2.5f, 10.6f, -1.5f);
		floor(0, -8, 4, -6.8f);
		const Floor                 house(triangles, { 0, 0, 0 });
		const Squad::Vec            shot{ -6, 0 };
		std::vector<Squad::Soldier> squad{ { 1, { 18, 0 } }, { 2, { 12, -6 } }, { 3, { 14, -8 } }, { 4, { 6, -10 } } };
		const auto                  plan = house.PlanFlank(shot, squad);
		check(plan && plan->pinner == 1 && plan->runners.size() == 2, "the one who sees the place pins it, two go around");
		check(!house.PlanFlank(shot, { squad[0], squad[1] }), "two are too few");
		if (plan) {
			for (const auto& runner : plan->runners) {
				check(runner.stops.back().y < -5, "by the other way out");
			}
			// They do as they are told, on straight lines.
			Flank flank(*plan, 0);
			float now = 0;
			for (; now < 40 && flank.CurrentState() == Flank::State::kGoing; now += 0.25f) {
				const auto orders = flank.Think(squad, now);
				for (auto& soldier : squad) {
					const auto& order = orders.at(soldier.id);
					const float left = std::hypot(order.place.x - soldier.at.x, order.place.y - soldier.at.y);
					const float step = std::min(1.0f, 0.75f / std::max(left, 0.01f));
					soldier.at = { soldier.at.x + (order.place.x - soldier.at.x) * step, soldier.at.y + (order.place.y - soldier.at.y) * step };
				}
			}
			check(flank.CurrentState() == Flank::State::kThere && flank.CameAt(), "and they get there");
			Flank alone(*plan, 0);
			alone.Think({ squad[0] }, 1);
			check(alone.CurrentState() == Flank::State::kFailed, "unless they die");
		}
		check(!house.OutOfTightSpot({ 12, 0 }), "nobody is moved out of an open place");
		const auto through = house.WayAround({ 12, 0 }, { -3, -7.4f }, -1);
		const auto around = house.WayAround({ 12, 0 }, { -3, -7.4f }, house.RoomAt({ 10, -8 }).id);
		check(through.size() == 1 && around.size() >= 2 && around.front().y > -5, "a way that keeps out of a room");
	}

	{
		// Three rooms in a row, four enemies, orders followed on the spot.
		std::vector<SweepRoom> rooms(3);
		for (int i = 0; i < 3; ++i) {
			const float x = 10.0f * static_cast<float>(i);
			rooms[i] = { { { x, 0 }, { x, 10 } }, { { x, 5 }, { x + 1, 5 } }, x, { { x, 1 }, { x, 9 } } };
		}
		const auto Walk = [](const Squad::Vec& a_from, const Squad::Vec& a_to) { return std::hypot(a_from.x - a_to.x, a_from.y - a_to.y); };
		const auto Run = [&](Sweep& a_sweep, std::vector<Squad::Soldier> a_squad, float a_limit) {
			float now = 0;
			for (; now < a_limit && !a_sweep.IsDone(); now += 0.25f) {
				const auto orders = a_sweep.Think(a_squad, now, Walk);
				for (auto& soldier : a_squad) {
					soldier.at = orders.at(soldier.id).place;
				}
			}
			return now;
		};
		const std::vector<Squad::Soldier> squad{ { 1, { 0, -3 } }, { 2, { 1, -3 } }, { 3, { 0, 13 } }, { 4, { 1, 13 } } };

		Sweep      together{ rooms, true };
		const auto first = together.Think(squad, 0, Walk);
		check(std::ranges::all_of(first, [](const auto& a_order) { return a_order.second.room == 0; }), "both pairs take the first room");
		check(first.at(1).place.y == first.at(2).place.y && first.at(3).place.y == first.at(4).place.y && first.at(1).place.y != first.at(3).place.y,
			"each pair its own doorway");
		check(Run(together, squad, 60) < 30 && together.Checked() == 3, "and then the others");

		Sweep      apart{ rooms, false };
		const auto spread = apart.Think(squad, 0, Walk);
		check(spread.at(1).room != spread.at(3).room, "without that they spread out at once");

		Sweep lonely{ rooms, true };
		lonely.Think(squad, 0, Walk);
		const auto left = lonely.Think({ squad[0], squad[2] }, 0.25f, Walk);
		check(left.at(1).room == left.at(3).room && left.at(1).room >= 0, "two who lost their partners join up");
		check(Run(lonely, { squad[0], squad[2] }, 90) < 90, "and finish the search");

		auto stuck = squad;
		Sweep blocked{ rooms, true };
		float now = 0;
		for (; now < 300 && !blocked.IsDone(); now += 0.25f) {
			blocked.Think(stuck, now, Walk);
		}
		check(blocked.IsDone(), "nobody searches forever if the way is blocked");

		// Moves for 2 s, then looks around for 4 s, 25 m from the first room.
		std::vector<Squad::Soldier> slow{ { 1, { 0, -25 } }, { 2, { 1, -25 } } };
		Sweep careful{ rooms, true };
		int   given = -1;
		for (now = 0; now < 60 && slow[0].at.y < -1.5f; now += 0.25f) {
			const auto order = careful.Think(slow, now, Walk).at(1);
			given = order.job == Sweep::Job::kApproach ? order.room : -1;
			if (std::fmod(now, 6.0f) < 2.0f) {
				slow[0].at.y += 0.75f;
				slow[1].at.y += 0.75f;
			}
		}
		check(now > 17 && now < 40 && given == 0, "a slow pair isn't sent on before it gets there");

		Sweep alarmed{ rooms, true };
		alarmed.settings.hold = 10;
		std::set<int> held;
		for (const auto& [id, order] : alarmed.Think({ squad[0], squad[1], squad[2] }, 0, Walk)) {
			check(order.job == Sweep::Job::kHold, "after an alarm everyone takes a doorway");
			held.insert(order.room);
		}
		check(held.size() == 3, "each a different one");
		const auto joined = alarmed.Think(squad, 5, Walk);
		check(joined.at(4).job == Sweep::Job::kHold && !held.contains(joined.at(4).room), "whoever joins takes one that is left");
		check(alarmed.Think(squad, 10, Walk).at(1).job == Sweep::Job::kApproach, "then they check the rooms");
	}

	{
		// Going back along a line, 40 m to the friends at 0.
		struct Line : Retreat::World
		{
			float      Left(const Squad::Vec& a_from) const override { return a_from.x; }
			Squad::Vec Stop(const Squad::Vec&, float a_left) const override { return { a_left, 0 }; }
		} line;
		Retreat                     retreat{ line, 0 };
		std::vector<Squad::Soldier> two{ { 1, { 40, 0 } }, { 2, { 36, 0 } } };
		float                       now = 0;
		std::set<int>               ran;
		for (; now < 90 && retreat.CurrentState() == Retreat::State::kGoing; now += 0.25f) {
			const auto orders = retreat.Think(two, now);
			int        running = 0;
			for (auto& soldier : two) {
				if (const auto& order = orders.at(soldier.id); order.job == Retreat::Job::kRun) {
					++running;
					ran.insert(soldier.id);
					soldier.at.x = std::max(order.place.x, soldier.at.x - 1);
				}
			}
			check(running <= 1, "never both at once");
		}
		check(retreat.CurrentState() == Retreat::State::kHome && ran.size() == 2 && now < 30, "both get there in turns");

		Retreat unseen{ line, 0 };
		check(unseen.Think({ { 1, { 40, 0 } }, { 2, { 36, 0 } } }, 0.25f, false).at(1).job != unseen.Think({ { 1, { 40, 0 } }, { 2, { 36, 0 } } }, 0.5f, false).at(2).job, "one at a time at first");
		const auto both = unseen.Think({ { 1, { 40, 0 } }, { 2, { 36, 0 } } }, 3, false);
		check(both.at(1).job == Retreat::Job::kRun && both.at(2).job == Retreat::Job::kRun, "both at once when nobody sees the player");

		Retreat alone{ line, 0 };
		now = 0;
		for (Squad::Soldier one{ 1, { 40, 0 } }; now < 90 && alone.CurrentState() == Retreat::State::kGoing; now += 0.25f) {
			if (const auto order = alone.Think({ one }, now).at(1); order.job == Retreat::Job::kRun) {
				one.at.x = std::max(order.place.x, one.at.x - 1);
			}
		}
		check(alone.CurrentState() == Retreat::State::kHome, "one alone just runs");

		Retreat    stuck{ line, 0 };
		const auto far = stuck.Think({ { 1, { 40, 0 } } }, 0).at(1).place.x;
		check(stuck.Think({ { 1, { 39, 0 } } }, 4).at(1).place.x == far && stuck.Think({ { 1, { 39, 0 } } }, 5).at(1).place.x == 34, "one who gets nowhere gets a nearer stop");

		Retreat dead{ line, 0 };
		dead.Think({}, 1);
		check(dead.CurrentState() == Retreat::State::kFailed, "nobody is left");
	}
	{
		// The player came into a room of the house above, close to one of them, who can leave by the other doorway.
		std::vector<Floor::Triangle> triangles;
		const auto                   floor = [&](float a_x0, float a_y0, float a_x1, float a_y1) {
			triangles.push_back({ { { a_x0, a_y0, 0 }, { a_x1, a_y0, 0 }, { a_x1, a_y1, 0 } } });
			triangles.push_back({ { { a_x0, a_y0, 0 }, { a_x1, a_y1, 0 }, { a_x0, a_y1, 0 } } });
		};
		floor(0, 0, 8, 8);
		floor(9, 0, 17, 8);
		floor(8, 3.4f, 9, 4.6f);
		floor(3.4f, -1, 4.6f, 0);
		floor(-20, -20, 40, -1);
		const Floor  house(triangles, { 4, 2, 0 });
		Squad::Siege siege(house, 1);
		std::vector<Squad::Soldier> squad{ { 1, { 6, 5 } }, { 2, { 12, 4 } }, { 3, { 4, -8 } } };
		const auto                  first = siege.Think(squad, { 4, 2 }, 0).at(1);
		check(first.job == Squad::Job::kFallBack && house.RoomAt(first.place).id == house.RoomAt({ 13, 4 }).id, "out by the doorway the player isn't at");
		squad[0].at = first.place;
		check(siege.Think(squad, { 4, 2 }, 1).at(1).job != Squad::Job::kFallBack && !siege.IsAnyoneLeaving(), "and then like the others");
		Squad::Siege cornered(house, 1);
		check(cornered.Think({ { 1, { 1, 7 } }, squad[1], squad[2] }, { 5, 4 }, 0).at(1).job == Squad::Job::kFree, "without such a doorway they stay");
	}

	if (failures == 0) {
		std::puts("all passed");
	}
	return failures;
}
