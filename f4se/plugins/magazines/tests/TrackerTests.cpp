#include "AutoReload.h"
#include "Icons.h"
#include "PendingReload.h"
#include "SlowReload.h"
#include "Tracker.h"

#include <cstdio>

void CrankQueueTests();
void StuckReloadTests();

int main()
{
	CrankQueueTests();
	StuckReloadTests();
	using Pouch = std::vector<Tracker::Rounds>;
	using Change = Tracker::Change;

	int        failures = 0;
	const auto check = [&](bool a_ok, const char* a_what) {
		if (!a_ok) {
			std::printf("FAILED: %s\n", a_what);
			++failures;
		}
	};
	const auto rounds = [](const Tracker::Pouch& a_pouch) {
		Pouch out;
		for (const auto& magazine : a_pouch) {
			out.push_back(magazine.rounds);
		}
		return out;
	};
	const auto sorted = [&](const Tracker::Pouch& a_pouch) {
		auto out = rounds(a_pouch);
		std::ranges::sort(out, std::greater{});
		return out;
	};
	{
		check(Tracker::LooseUpTo("sks.esp|000800|SKS") == 0, "a gun on the list is loose whatever it holds");
		check(Tracker::LooseUpTo("sks.esp|000800|SKS|10\r") == 10, "a fourth field limits that");
		check(Tracker::LooseUpTo("sks.esp|000800|SKS|") == 0, "an empty one doesn't");
	}
	const Tracker::Gun rifle{ .weapon = 1, .ammo = 10, .capacity = 30, .loaded = 30, .carried = 200, .spares = 4 };
	const auto         fire = [](Tracker& a_tracker, Tracker::Gun& a_gun, Tracker::Rounds a_rounds) {
        a_gun.loaded -= a_rounds;
        a_gun.carried -= a_rounds;
        return a_tracker.Update(a_gun, false, 0.01f);
	};
	const auto reload = [](Tracker& a_tracker, Tracker::Gun& a_gun) {
		a_gun.loaded = a_tracker.Reload(a_gun).value_or(std::min(a_gun.capacity, a_gun.carried));
		a_tracker.Update(a_gun, false, 0.01f);
	};

	using Step = Tracker::Step;
	using Kind = Step::Kind;
	const auto can = [](const Tracker& a_tracker, const Tracker::Gun& a_gun) { return a_tracker.Decide(a_gun).kind != Kind::kRefuse; };
	const auto out = [](const Tracker& a_tracker, const Tracker::Gun& a_gun) { return a_tracker.Decide(a_gun).kind == Kind::kLoose; };

	for (auto left : { 0u, 1u, 12u, 30u, 31u }) {
		for (auto spare = 1u; spare <= 30; ++spare) {
			Tracker t;
			auto g = rifle;
			g.chamber = true;
			g.loaded = left;
			g.carried = left + spare;
			t.Update(g, true, 1);
			const auto old = left ? left - 1 : 0;
			check(can(t, g) == (spare > old), "compare just the magazine");
			check(Tracker::Full(g) == (left == 31), "already full");
			if (can(t, g)) {
				check(t.NextRounds(g) == spare, "window excludes the chamber");
				reload(t, g);
				check(g.loaded == spare + (left != 0), "partial or full incoming magazine");
				check(rounds(t.Spares(g)) == (old ? Pouch{ old } : Pouch{}), "return only the magazine");
				check(g.loaded + old == g.carried, "conservation");
				check(t.Reload(g) == g.loaded, "duplicate completion");
			}
		}
	}
	{
		Tracker t;
		auto g = rifle;
		g.chamber = true;
		g.carried = 120;
		t.Update(g, true, 1);
		for (auto n : { 0u, 7u, 12u, 29u }) {
			fire(t, g, n);
			t.Update(g, true, 1);
			reload(t, g);
			auto total = g.loaded;
			for (auto spare : t.Spares(g)) {
				total += spare.rounds;
			}
			check(total == g.carried, "several swaps and shots conserve rounds");
		}
		t.Update(g, false, 6);
		check(t.Spares(g).front().rounds == 30, "peace tops up only spares");
	}
	{
		Tracker t;
		auto g = rifle;
		g.chamber = true;
		g.loaded = 12;
		check(!t.Draw(1, 10) && Tracker::Restore(g, 30) == 30, "fresh equip has no bonus");
		check(t.Reload(g) == 31, "outside a fight");
		g.loaded = 31;
		t.Update(g, true, 1);
		t.Update(g, false, 6);
		check(!t.GetState().tracking && t.Draw(1, 10) == 31, "peace keeps a real surplus");
		fire(t, g, 1);
		t.Update(g, false, 6);
		check(!t.Draw(1, 10), "spent surplus stays spent");
		g.loaded = 12;
		g.spares = 0;
		t.Update(g, true, 1);
		check(t.Reload(g) == 31, "loose reload");
		g.carried = 17;
		check(t.Reload(g) == 17, "loose limited by inventory");
		g.capacity = 1;
		g.loaded = 1;
		check(Tracker::Full(g) && !Tracker::Chamber(g), "single shot");
		g = rifle;
		check(!Tracker::Chamber(g) && Tracker::Full(g), "off, NPC or excluded");
	}
	{
		Tracker t;
		auto g = rifle;
		g.chamber = true;
		g.loaded = 12;
		g.others = { { 20, 30 } };
		g.plan = { 20, 10 };
		g.spares = 2;
		t.Update(g, true, 1);
		t.Choose(1, 20);
		check(t.NextRounds(g) == 30, "different ammo");
		g.ammo = 20;
		g.loaded = 0;
		g.others = { { 10, g.carried } };
		g.carried = 30;
		t.Update(g, true, 1);
		reload(t, g);
		check(g.loaded == 30 && t.Spares(g) == Tracker::Pouch{ { 10, 30 }, { 10, 12 } }, "switch returns all old ammo");
	}
	{
		Tracker t;
		auto g = rifle;
		g.chamber = true;
		t.Update(g, true, 1);
		g.capacity = 60;
		reload(t, g);
		check(g.loaded == 31 && t.Draw(1, 10) == 31, "larger attachment keeps old spare size");
		Tracker restored;
		restored.SetState(t.GetState());
		check(restored.Draw(1, 10) == 31, "saved round");
		g.capacity = 20;
		check(Tracker::Restore(g, 31) == 21 && t.NextRounds(g) == 20, "smaller magazine leaves surplus loose");
	}

	{
		Tracker t;
		auto g = rifle;
		g.chamber = true;
		g.loaded = 31;
		g.carried = 31;
		g.spares = 1;
		g.others = { { 20, 18 } };
		g.plan = { 20 };
		t.Update(g, true, 1);
		t.Choose(1, 20);
		check(t.Decide(g).kind == Kind::kSwitch, "chosen change even at plus one");
		g.ammo = 20;
		g.loaded = 0;
		g.carried = 18;
		g.others = { { 10, 31 } };
		t.Update(g, true, 1);
		reload(t, g);
		check(g.loaded == 18 && t.Spares(g) == Tracker::Pouch{ { 10, 30 } }, "31 old rounds become 30 and one loose");
		check(g.others.at(10) - t.Spares(g).front().rounds == 1, "the old chamber stays in inventory");
	}
	{
		Tracker t;
		auto g = rifle;
		g.chamber = true;
		g.spares = 1;
		t.Update(g, true, 1);
		fire(t, g, 30);
		reload(t, g);
		fire(t, g, 18);
		t.Update(g, true, 1);
		check(out(t, g) && t.NextRounds(g) == 30 && t.Reload(g) == 31, "slow reload with a chamber");
		g.loaded = g.carried = 0;
		check(!t.Reload(g), "no ammo never requests a zero fill");
	}
	for (const bool rigFirst : { false, true }) {
		for (const bool combat : { false, true }) {
			Tracker tracker;
			auto    gun = rifle;
			gun.spares = 1;
			tracker.Update(gun, false, 0.01f);
			if (!combat) {
				--gun.loaded;  // a hidden shot starts tracking too
				--gun.carried;
			}
			if ((rigFirst && combat) || tracker.NeedsRig(gun, combat)) {
				gun.spares = 4;
			}
			tracker.Update(gun, combat, 0.01f);
			check(tracker.Spares(gun).size() == 4, "first pouch uses the new rig in either order");
			check(!tracker.NeedsRig(gun, combat), "an existing pouch needs no new scan");
			gun.spares = 4;
			tracker.Update(gun, combat, 0.25f);
			check(tracker.Spares(gun).size() == 4, "the settled count matches the first frame");
		}
	}
	{
		PendingReload pending;
		pending.reload.Dropped(1);
		pending.draw.Dropped(1);
		pending.cranks.Press(0, 1, false);
		pending.checked = pending.pressedDrawn = pending.pressedSheathed = pending.heldBack = true;
		pending.refusal = { 0.5, true };
		pending.refusalSeconds = 1.0f;
		pending.slow.Start(1, true, 3.0f);
		pending.slow.Watch(1, true, true, 6.0f);
		pending.slow.Finished();
		const AutoReload::Gun empty{ 1, 10, 0, 100 };
		for (int i = 0; i < AutoReload::MOST_STARTS; ++i) {
			check(pending.automatic.Update(empty, true, 1.1f), "automatic attempt before loading");
			pending.automatic.Started();
		}
		check(!pending.automatic.Update(empty, true, 1.1f), "automatic attempts exhausted");
		pending.Reset();
		check(pending.reload.Update(1, true, false, 0.31f) == StuckReload::Do::kNothing, "no retry on load");
		check(pending.draw.Update(1, true, false, 0.31f) == StuckReload::Do::kNothing, "no draw on load");
		check(pending.cranks.Press(0, 1, false), "no queued crank");
		check(!pending.checked && !pending.pressedDrawn && !pending.pressedSheathed && !pending.heldBack, "no key state");
		check(pending.refusalSeconds == 0 && pending.refusal == Icons::Refusal{}, "no pending cue");
		check(!pending.slow.Active(), "no slow phase");
		pending.slow.Watch(1, true, false, 0.01f);
		pending.slow.Start(1, true, 3.0f);
		check(pending.slow.Pause() == 2 * SlowReload::USUAL_SECONDS, "discard unfinished measurement");
		check(!pending.automatic.Update(empty, true, 0.1f) && pending.automatic.Update(empty, true, 0.16f), "fresh automatic attempts");
		pending.reload.Dropped(1);
		pending.reload.Update(1, true, false, 0.31f);
		pending.slow.Watch(1, true, true, 4.0f);
		pending.slow.Finished();
		pending.slow.Watch(1, true, false, 0.01f);
		pending.Reset();
		check(pending.reload.Update(1, true, false, 0.31f) == StuckReload::Do::kNothing, "no animation retry on load");
		pending.slow.Start(1, true, 3.0f);
		check(pending.slow.Pause() == 8.0f, "keep completed timing samples");
	}
	{
		check(Icons::NeedsText(false, 2, true), "explain the first refusal");
		check(Icons::NeedsText(true, 2, false), "repeat the message when the HUD hides populated icons");
		check(Icons::NeedsText(true, 0, true), "no slots to blink");
		check(!Icons::NeedsText(true, 2, true), "visible icons suffice after the first refusal");
	}
	{
		Tracker tracker;
		auto    gun = rifle;
		gun.loaded = 1;
		tracker.Update(gun, false, 0.01f);
		check(fire(tracker, gun, 1) == Change::kStarted, "the last round starts tracking in peace");
		tracker.Update(Tracker::Gun{ 2, 20, 10, 10, 50, 1 }, false, 0.01f);
		check(tracker.Draw(gun.weapon, gun.ammo) == 0, "redrawing after the opening shot keeps the gun empty");
	}
	{
		Tracker tracker;
		auto    gun = rifle;
		check(rounds(tracker.Spares(gun)) == Pouch{ 30, 30, 30, 30 }, "ammo splits into full magazines");
		gun.carried = 75;
		check(rounds(tracker.Spares(gun)) == Pouch{ 30, 15 }, "the last magazine takes what is left");
		gun.carried = 30;
		check(tracker.Spares(gun).empty(), "loaded rounds are not spares");
	}
	{
		Tracker tracker;
		auto    gun = rifle;
		check(tracker.Update(gun, false, 1.0f) == Change::kNone, "nothing happens in peace");
		check(!tracker.Reload(gun), "reloads in peace are the game's own");
		check(fire(tracker, gun, 12) == Change::kStarted, "a shot starts tracking");
		check(can(tracker, gun), "can swap for a full magazine");
		reload(tracker, gun);
		check(gun.loaded == 30, "gets a full magazine");
		check(sorted(tracker.Spares(gun)) == Pouch{ 30, 30, 30, 18 }, "the old magazine keeps its rounds");

		for (int i = 0; i < 3; ++i) {
			fire(tracker, gun, 30);
			reload(tracker, gun);
		}
		check(gun.loaded == 30 && rounds(tracker.Spares(gun)) == Pouch{ 18 }, "empty magazines are used up");
		fire(tracker, gun, 5);
		check(!can(tracker, gun), "no reload for an emptier magazine");
		fire(tracker, gun, 25);
		reload(tracker, gun);
		check(gun.loaded == 18, "loads the partial magazine");
		fire(tracker, gun, 18);
		check(can(tracker, gun) && !tracker.Reload(gun), "with no spares left, loose ammo is used");

		check(tracker.Update(gun, false, 3.0f) == Change::kNone, "peace has to last");
		check(tracker.Update(gun, true, 3.0f) == Change::kNone, "combat restarts the timer");
		check(tracker.Update(gun, false, 4.0f) == Change::kNone, "still counting");
		check(tracker.Update(gun, false, 1.5f) == Change::kEnded, "then it ends");
		check(tracker.Spares(gun).size() == 2 && tracker.Spares(gun)[0].rounds == 30, "and everything is topped up");
	}
	{
		Tracker tracker;
		auto    gun = rifle;
		tracker.Update(gun, true, 0.0f);
		fire(tracker, gun, 20);
		tracker.Update(std::nullopt, true, 0.0f);
		check(tracker.Draw(1, 10) == 10u, "a gun keeps its rounds when put away");
		check(!tracker.Draw(1, 11), "but not for another ammo type");
		check(!tracker.Draw(2, 10), "another gun is filled as usual");

		auto drawn = gun;
		drawn.loaded = 0;
		tracker.Update(drawn, true, 0.0f);
		check(tracker.Draw(1, 10) == 10u, "a gun being drawn doesn't count as empty");
		tracker.Update(gun, true, 0.0f);
		fire(tracker, gun, 10);
		check(tracker.Draw(1, 10) == 0u, "a gun that was shot empty does");
	}
	{
		// Two magazines of 11, two of the standard 10. A switch is new ammo, nothing loaded, then a reload.
		constexpr Tracker::ID STANDARD{ 10 }, PIERCING{ 11 }, HOLLOW{ 12 };
		const std::vector<Tracker::ID> types{ STANDARD, PIERCING, HOLLOW };

		std::map<Tracker::ID, Tracker::Rounds> bag{ { STANDARD, 200 }, { PIERCING, 70 }, { HOLLOW, 0 } };
		Tracker tracker;
		auto    gun = rifle;
		gun.standard = STANDARD;
		gun.plan = { PIERCING, 0, PIERCING, 0 };
		const auto look = [&] {
			gun.carried = bag[gun.ammo];
			gun.others = bag;
			gun.others.erase(gun.ammo);
		};
		const auto shoot = [&](Tracker::Rounds a_rounds) {
			gun.loaded -= a_rounds;
			bag[gun.ammo] -= a_rounds;
			look();
			tracker.Update(gun, true, 0.01f);
		};
		const auto swap = [&](Tracker::ID a_ammo) {
			gun.ammo = a_ammo;
			gun.loaded = 0;
			look();
			tracker.Update(gun, true, 0.01f);
			tracker.Update(gun, true, 2.0f);
			reload(tracker, gun);
		};
		const auto count = [&](Tracker::ID a_ammo) { return std::ranges::count(tracker.Spares(gun), a_ammo, &Tracker::Magazine::ammo); };

		look();
		check(tracker.Spares(gun) == Tracker::Pouch{ { PIERCING, 30 }, { STANDARD, 30 }, { PIERCING, 30 }, { STANDARD, 30 } }, "each magazine has its own ammo");
		tracker.Choose(gun.weapon, PIERCING);
		check(tracker.Decide(gun) == Step{ Kind::kSwitch, PIERCING }, "in peace the choice goes in, even with a full gun");
		check(tracker.NextRounds(gun) == 30, "with a full magazine");
		tracker.Choose(gun.weapon, STANDARD);
		check(tracker.Decide(gun) == Step{ Kind::kReload, STANDARD }, "and can be taken back");
		check(tracker.Choices(gun, types) == std::vector{ STANDARD, PIERCING }, "only what is carried can be chosen");

		tracker.Update(gun, true, 0.01f);
		shoot(10);
		check(tracker.Decide(gun) == Step{ Kind::kReload, STANDARD }, "the reload key takes the same ammo");
		tracker.Choose(gun.weapon, PIERCING);
		check(tracker.Next(gun) == PIERCING && tracker.Decide(gun) == Step{ Kind::kSwitch, PIERCING }, "unless another was chosen");
		swap(PIERCING);
		check(gun.loaded == 30 && count(PIERCING) == 1 && sorted(tracker.Spares(gun)) == Pouch{ 30, 30, 30, 20 }, "the half used magazine keeps its rounds and ammo");
		tracker.Choose(gun.weapon, STANDARD);
		check(tracker.NextRounds(gun) == 30, "the fullest one of the chosen ammo goes in next");
		tracker.Choose(gun.weapon, gun.ammo);
		check(tracker.Decide(gun).kind == Kind::kRefuse, "the choice is used up, and the gun is full");

		shoot(30);
		reload(tracker, gun);
		shoot(5);
		check(count(PIERCING) == 0 && tracker.Decide(gun) == Step{ Kind::kSwitch, STANDARD }, "without another of the same ammo, any magazine goes in");
		check(tracker.NextRounds(gun) == 30, "and its rounds are known before");
		check(tracker.Choices(gun, types) == std::vector{ STANDARD }, "and only what is in a magazine can be chosen");
		check(Tracker::After({ STANDARD }, STANDARD, PIERCING) == STANDARD, "the key chooses it although it is the only one");
		check(Tracker::After({ STANDARD }, STANDARD, STANDARD) == 0, "but not if it is what is loaded");
		check(Tracker::After({ STANDARD, PIERCING }, STANDARD, STANDARD) == PIERCING && Tracker::After({ STANDARD, PIERCING }, PIERCING, STANDARD) == STANDARD, "and goes round with more");
		gun.loaded = 30;
		check(tracker.Decide(gun).kind == Kind::kRefuse, "but a full magazine stays, unless the player chose");
		gun.loaded = 25;
		tracker.Update(gun, true, 2.0f);
		swap(STANDARD);
		check(gun.loaded == 30 && count(PIERCING) == 1 && count(STANDARD) == 2, "and the piercing one is a spare again");

		for (int i = 0; i < 3; ++i) {
			shoot(gun.loaded);
			tracker.Update(gun, true, 2.0f);
			const auto step = tracker.Decide(gun);
			const auto expected = tracker.NextRounds(gun);
			if (step.kind == Kind::kSwitch) {
				swap(step.ammo);
			} else {
				reload(tracker, gun);
			}
			check(expected == gun.loaded, "a part-used magazine brings the rounds that were announced");
		}
		check(gun.ammo == PIERCING && gun.loaded == 25 && tracker.Spares(gun).empty(), "the last magazine is the piercing one");
		shoot(25);
		check(tracker.Decide(gun).kind == Kind::kLoose && tracker.Decide(gun).ammo == PIERCING, "then loose rounds of what is loaded");
		check(tracker.NextRounds(gun) == std::min(gun.capacity, gun.carried), "as many as fit");
		bag[PIERCING] = 0;
		look();
		check(tracker.Decide(gun) == Step{ Kind::kLoose, STANDARD }, "or of whatever is left");
		const auto saved = tracker.GetState();
		tracker.SetState(saved);
		check(tracker.GetState().pouches == saved.pouches, "a save keeps the ammo of each magazine");
	}
	{
		Tracker tracker;
		auto    gun = rifle;
		gun.ammo = 11;
		gun.standard = 10;
		gun.others = { { 10, 45 } };
		gun.plan = { Tracker::NOT_READY, 99, 11 };
		check(tracker.Spares(gun) == Tracker::Pouch{ { 10, 30 }, { 11, 30 }, { 10, 15 } }, "one is still being filled, one was meant for another gun, and the rest are standard");
		gun.others = {};
		gun.plan = { 0, 10 };
		check(tracker.Spares(gun).size() == 4, "without standard ammo they get what is loaded, also those that can't get theirs any more");
		gun.others = { { 10, 0 } };
		check(tracker.Spares(gun).size() == 3, "but a type the gun can load is not replaced");
	}
	{
		// The last magazine makes way for loose rounds of another type.
		Tracker tracker;
		auto    gun = rifle;
		gun.ammo = 10;
		gun.spares = 1;
		gun.carried = 30;
		gun.loaded = 30;
		gun.others = { { 11, 60 } };
		tracker.Update(gun, true, 0.01f);
		gun.carried = gun.loaded = 18;
		tracker.Update(gun, true, 0.01f);
		tracker.Choose(gun.weapon, 11);
		check(tracker.Decide(gun) == Step{ Kind::kLoose, 11 } && tracker.NextRounds(gun) == 30, "loose rounds of the chosen type");
		gun.ammo = 11;
		gun.loaded = 0;
		gun.carried = 60;
		gun.others = { { 10, 18 } };
		tracker.Update(gun, true, 0.01f);
		check(tracker.Spares(gun) == Tracker::Pouch{ { 10, 18 } }, "the magazine that came out is the only spare");
		check(tracker.NextRounds(gun, true) == 30, "but the reload under way doesn't bring it");
		reload(tracker, gun);
		check(gun.loaded == 30, "and fills the gun");
	}
	{
		// A tube shotgun.
		Tracker tracker;
		auto    gun = rifle;
		gun.spares = 0;
		gun.others = { { 11, 8 } };
		tracker.Update(gun, true, 0.0f);
		tracker.Choose(gun.weapon, 11);
		check(tracker.Decide(gun) == Step{ Kind::kSwitch, 11 }, "takes any shell that is carried, in a fight too");
		gun.others = { { 11, 0 } };
		tracker.Update(gun, true, 0.0f);
		check(tracker.Decide(gun) == Step{ Kind::kReload, 10 }, "and forgets one that has run out");
	}
	{
		Tracker tracker;
		auto    gun = rifle;
		tracker.Update(gun, true, 0.0f);
		fire(tracker, gun, 10);
		reload(tracker, gun);
		gun.carried = 75;  // the rest was dropped
		check(sorted(tracker.Spares(gun)) == Pouch{ 30, 15 }, "never more rounds than carried");
		gun.carried = 0;
		gun.loaded = 0;
		check(tracker.Spares(gun).empty(), "no ammo, no magazines");
	}
	{
		Tracker tracker;
		auto    gun = rifle;
		gun.spares = 0;
		tracker.Update(gun, false, 0.0f);
		check(fire(tracker, gun, 2) == Change::kStarted, "guns without magazines start tracking too");
		check(can(tracker, gun) && !tracker.Reload(gun), "but reload as usual");
	}
	{
		Tracker tracker;
		auto    gun = rifle;
		check(tracker.Slots(gun) == 4, "shows every spare the ammo fills");
		gun.carried = 75;
		check(tracker.Slots(gun) == 2, "but none that it can't fill");
		tracker.Update(gun, false, 0.0f);
		fire(tracker, gun, 30);
		reload(tracker, gun);
		check(tracker.Spares(gun).size() == 1 && tracker.Slots(gun) == 2, "a magazine used in a fight stays as an outline");
		tracker.Update(gun, false, 6.0f);
		check(tracker.Slots(gun) == 1, "until the fight is over");
		gun.carried = 0;
		gun.loaded = 0;
		check(tracker.Slots(gun) == 0, "no ammo, no icons");
		tracker.Update(gun, true, 0.0f);
		check(tracker.Slots(gun) == 0, "in a fight too");
		gun.carried = 60;
		tracker.SetState({});
		check(tracker.Slots(gun) == 2, "picked up ammo fills magazines");
	}
	{
		constexpr float       FRAME = 0.1f;
		AutoReload            autoReload;
		const AutoReload::Gun full{ .weapon = 1, .ammo = 10, .loaded = 1, .carried = 60 };
		const AutoReload::Gun empty{ .weapon = 1, .ammo = 10, .loaded = 0, .carried = 59 };
		const AutoReload::Gun out{ .weapon = 1, .ammo = 10, .loaded = 0, .carried = 0 };
		const auto            asks = [&](const std::optional<AutoReload::Gun>& a_gun, bool a_ready, int a_frames) {
			int count = 0;
			for (int i = 0; i < a_frames; ++i) {
				count += autoReload.Update(a_gun, a_ready, FRAME);
			}
			return count;
		};
		check(asks(full, true, 50) == 0, "a loaded gun doesn't reload by itself");
		check(asks(empty, true, 1) == 0, "nor one that was empty for a single frame");
		check(asks(empty, true, 3) == 1, "but one that stays empty");
		check(asks(empty, true, 3) == 1, "and it asks again if the game refused");
		autoReload.Started();
		check(asks(empty, false, 50) == 0, "not during a reload");
		check(asks(full, true, 50) == 0, "nor after it");
		check(asks(out, true, 50) == 0, "no ammo, no reload");
		check(asks(std::nullopt, true, 50) == 0, "no gun, no reload");

		int starts = 0;
		for (int i = 0; i < 500; ++i) {
			if (autoReload.Update(empty, true, FRAME)) {
				autoReload.Started();
				++starts;
			}
		}
		check(starts == AutoReload::MOST_STARTS, "a gun that stays empty doesn't reload forever");
		asks(full, true, 1);
		check(asks(empty, true, 4) == 1, "but does again the next time it is shot empty");
	}
	{
		const auto within = [](const std::vector<Icons::Shape>& a_shapes) {
			for (const auto& shape : a_shapes) {
				for (const auto& contour : shape.contours) {
					for (const auto& [x, y] : contour) {
						if (x < Icons::LEFT || x > Icons::LEFT + Icons::WIDTH || y < Icons::TOP || y > Icons::TOP + Icons::HEIGHT) {
							return false;
						}
					}
				}
			}
			return true;
		};
		check(Icons::Draw({}, 0).empty(), "no slots, no icons");
		check(Icons::Draw({ { 0.5 }, { 1.0 } }, 4).size() == 6, "four outlines, two of them filled");
		for (std::size_t slots = 1; slots <= Icons::MOST; ++slots) {
			check(within(Icons::Draw(std::vector<Icons::Magazine>(slots, { 1.0 }), slots)), "the icons fit where the number was");
		}
		check(within(Icons::Draw({ { 0.5 }, { 0.5 } }, 2, { 0.9 })) && within(Icons::Draw({ { 0.5 } }, 1, { 1.0 })), "the line of a refused reload fits too");
		check(Icons::Draw({ { 0.5 } }, 1, { 0.9, true })[0].alpha < 1.0, "and the magazines can blink");
		const auto shapes = Icons::Draw({ { 0.25 }, { 1.0 } }, 2);
		check(shapes[1].contours[0][0][1] < shapes[3].contours[0][0][1], "the fullest magazine comes first");
		const auto mixed = Icons::Draw({ { 1.0, true }, { 0.5 } }, 2);
		check(mixed[0].alpha == 1.0 && mixed[3].alpha == Icons::OTHER_ALPHA, "those with other ammo come last and are fainter");
	}
	{
		Tracker tracker;
		auto    gun = rifle;
		gun.spares = 1;
		check(!out(tracker, gun), "outside a fight there are always spares");
		tracker.Update(gun, true, 0.01f);
		fire(tracker, gun, 30);
		check(!out(tracker, gun), "one is left");
		reload(tracker, gun);
		tracker.Update(gun, true, 0.01f);
		check(out(tracker, gun), "and now none");
		gun.loaded = 20;
		gun.carried = 200;
		tracker.SetState({});
		tracker.Update(gun, true, 0.01f);
		check(tracker.Reload(gun) == 30u, "a swap");
		gun.loaded = 30;
		tracker.Update(gun, true, 0.17f);
		check(tracker.Reload(gun) == 30u && rounds(tracker.Spares(gun)) == Pouch{ 20 }, "an animation that ends twice swaps once");
		tracker.Update(gun, true, 2.0f);
		check(!can(tracker, gun) && !out(tracker, gun), "the spare is emptier, but there is one");
		auto loose = gun;
		loose.spares = 0;
		check(!out(tracker, loose), "a gun without magazines never runs out of them");
	}
	{
		using Do = SlowReload::Do;
		using Hands = SlowReload::Hands;
		constexpr float FRAME = 0.1f;
		SlowReload      slow;
		const auto      frames = [&](int a_count, Hands a_hands, Do a_awaited, bool a_reloading = false) {
			int seen = 0;
			for (int i = 0; i < a_count; ++i) {
				seen += slow.Update(1, a_hands, a_reloading, FRAME) == a_awaited;
			}
			return seen;
		};
		check(frames(5, Hands::kUp, Do::kNothing) == 5, "nothing happens unless it is asked for");

		for (int i = 0; i < 20; ++i) {
			slow.Watch(1, true, true, FRAME);
		}
		slow.Finished();
		for (int i = 0; i < 7; ++i) {
			slow.Watch(1, false, true, FRAME);  // the animation after the gun is loaded doesn't count
		}
		slow.Watch(1, false, false, FRAME);
		slow.Watch(1, true, true, FRAME);  // broken off, so it doesn't count
		slow.Watch(1, true, false, FRAME);
		slow.Start(1, true, 3.0f);
		check(std::abs(slow.Pause() - 4.0f) < 0.01f, "a reload of 2 seconds gets a pause of 4");
		check(slow.Update(1, Hands::kUp, false, FRAME) == Do::kLower && slow.Lowered(), "the gun goes down first");
		check(frames(5, Hands::kMoving, Do::kNothing) == 5, "it takes a moment");
		check(frames(33, Hands::kDown, Do::kNothing) == 33, "and stays there for the whole pause");
		check(frames(4, Hands::kDown, Do::kRaise) == 1 && !slow.Lowered(), "then it comes up");
		check(frames(4, Hands::kMoving, Do::kReload) == 0, "no reload before it is up");
		check(frames(4, Hands::kUp, Do::kReload) == 2, "the reload is asked for again if the game refuses");
		check(frames(1, Hands::kUp, Do::kNothing, true) == 1 && !slow.Active(), "and that was it");

		slow.Start(1, false, 3.0f);
		frames(10, Hands::kDown, Do::kNothing);
		check(slow.Active() && frames(1, Hands::kMoving, Do::kNothing) == 1 && !slow.Active(), "a gun drawn early doesn't reload");
		slow.Start(1, false, 3.0f);
		check(slow.Update(2, Hands::kUp, false, FRAME) == Do::kNothing && !slow.Active(), "nor does another gun");
		slow.Start(2, false, 2.0f);
		check(std::abs(slow.Pause() - SlowReload::USUAL_SECONDS) < 0.01f, "a gun that wasn't reloaded yet gets a guess");
		slow.Start(1, false, 3.0f);
		check(frames(200, Hands::kUp, Do::kRaise) == 1 && !slow.Active(), "a gun that never goes down doesn't get stuck");
	}
	return failures;
}
