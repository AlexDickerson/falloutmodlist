#include "Awareness.h"
#include "Search.h"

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
		awareness.Hear(nearby, { 1, 2, 3 }, 5);
		check(awareness.BeliefOf(2)->source == Source::kNoise && !awareness.IsFollowing(2, { 1, 2, 3 }, 5), "a noise gives a place only");
		check(!awareness.LastSeen(seenAt, 6), "a noise isn't a sighting");
		awareness.Look(nearby, true, seenAt, 7);
		awareness.Hear(nearby, { 1, 2, 3 }, 7);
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
		Search search;
		search.seconds = 60;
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

	if (failures == 0) {
		std::puts("all passed");
	}
	return failures;
}
