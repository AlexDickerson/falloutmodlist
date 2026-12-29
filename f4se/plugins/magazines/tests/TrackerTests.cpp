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
	using Pouch = Tracker::Pouch;
	using Change = Tracker::Change;

	int        failures = 0;
	const auto check = [&](bool a_ok, const char* a_what) {
		if (!a_ok) {
			std::printf("FAILED: %s\n", a_what);
			++failures;
		}
	};
	const auto sorted = [](Pouch a_pouch) {
		std::ranges::sort(a_pouch, std::greater{});
		return a_pouch;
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
		check(tracker.Spares(gun) == Pouch{ 30, 30, 30, 30 }, "ammo splits into full magazines");
		gun.carried = 75;
		check(tracker.Spares(gun) == Pouch{ 30, 15 }, "the last magazine takes what is left");
		gun.carried = 30;
		check(tracker.Spares(gun).empty(), "loaded rounds are not spares");
	}
	{
		Tracker tracker;
		auto    gun = rifle;
		check(tracker.Update(gun, false, 1.0f) == Change::kNone, "nothing happens in peace");
		check(!tracker.Reload(gun), "reloads in peace are the game's own");
		check(fire(tracker, gun, 12) == Change::kStarted, "a shot starts tracking");
		check(tracker.CanReload(gun), "can swap for a full magazine");
		reload(tracker, gun);
		check(gun.loaded == 30, "gets a full magazine");
		check(sorted(tracker.Spares(gun)) == Pouch{ 30, 30, 30, 18 }, "the old magazine keeps its rounds");

		for (int i = 0; i < 3; ++i) {
			fire(tracker, gun, 30);
			reload(tracker, gun);
		}
		check(gun.loaded == 30 && tracker.Spares(gun) == Pouch{ 18 }, "empty magazines are used up");
		fire(tracker, gun, 5);
		check(!tracker.CanReload(gun), "no reload for an emptier magazine");
		fire(tracker, gun, 25);
		reload(tracker, gun);
		check(gun.loaded == 18, "loads the partial magazine");
		fire(tracker, gun, 18);
		check(tracker.CanReload(gun) && !tracker.Reload(gun), "with no spares left, loose ammo is used");

		check(tracker.Update(gun, false, 3.0f) == Change::kNone, "peace has to last");
		check(tracker.Update(gun, true, 3.0f) == Change::kNone, "combat restarts the timer");
		check(tracker.Update(gun, false, 4.0f) == Change::kNone, "still counting");
		check(tracker.Update(gun, false, 1.5f) == Change::kEnded, "then it ends");
		check(tracker.Spares(gun).size() == 2 && tracker.Spares(gun)[0] == 30, "and everything is topped up");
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
		// What Ammo Switch does: new ammo, nothing loaded, then a reload.
		Tracker tracker;
		auto    gun = rifle;
		tracker.Update(gun, true, 0.0f);
		fire(tracker, gun, 10);
		auto piercing = gun;
		piercing.ammo = 11;
		piercing.loaded = 0;
		piercing.carried = 60;
		tracker.Update(piercing, true, 0.0f);
		check(sorted(tracker.GetState().pouches.at({ 1, 10 })) == Pouch{ 30, 30, 30, 30, 20 }, "the removed magazine is kept");
		reload(tracker, piercing);
		check(piercing.loaded == 30 && tracker.Spares(piercing) == Pouch{ 30 }, "loads the other ammo");
		gun.loaded = 0;
		tracker.Update(gun, true, 0.0f);
		reload(tracker, gun);
		check(gun.loaded == 30 && sorted(tracker.Spares(gun)) == Pouch{ 30, 30, 30, 20 }, "switching back finds the old magazines");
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
		check(tracker.CanReload(gun) && !tracker.Reload(gun), "but reload as usual");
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
		check(Icons::Draw({ 0.5, 1.0 }, 4).size() == 6, "four outlines, two of them filled");
		for (std::size_t slots = 1; slots <= Icons::MOST; ++slots) {
			check(within(Icons::Draw(std::vector<double>(slots, 1.0), slots)), "the icons fit where the number was");
		}
		check(within(Icons::Draw({ 0.5, 0.5 }, 2, { 0.9 })) && within(Icons::Draw({ 0.5 }, 1, { 1.0 })), "the line of a refused reload fits too");
		check(Icons::Draw({ 0.5 }, 1, { 0.9, true })[0].alpha < 1.0, "and the magazines can blink");
		const auto shapes = Icons::Draw({ 0.25, 1.0 }, 2);
		check(shapes[1].contours[0][0][1] < shapes[3].contours[0][0][1], "the fullest magazine comes first");
	}
	{
		Tracker tracker;
		auto    gun = rifle;
		gun.spares = 1;
		check(!tracker.OutOfSpares(gun), "outside a fight there are always spares");
		tracker.Update(gun, true, 0.01f);
		fire(tracker, gun, 30);
		check(!tracker.OutOfSpares(gun), "one is left");
		reload(tracker, gun);
		tracker.Update(gun, true, 0.01f);
		check(tracker.OutOfSpares(gun), "and now none");
		gun.loaded = 20;
		gun.carried = 200;
		tracker.SetState({});
		tracker.Update(gun, true, 0.01f);
		check(tracker.Reload(gun) == 30u, "a swap");
		gun.loaded = 30;
		tracker.Update(gun, true, 0.17f);
		check(tracker.Reload(gun) == 30u && tracker.Spares(gun) == Pouch{ 20 }, "an animation that ends twice swaps once");
		tracker.Update(gun, true, 2.0f);
		check(!tracker.CanReload(gun) && !tracker.OutOfSpares(gun), "the spare is emptier, but there is one");
		auto loose = gun;
		loose.spares = 0;
		check(!tracker.OutOfSpares(loose), "a gun without magazines never runs out of them");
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
		slow.Watch(1, false, false, FRAME);
		slow.Watch(1, true, true, FRAME);  // broken off, so it doesn't count
		slow.Watch(1, true, false, FRAME);
		slow.Start(1, true, 3.0f);
		check(std::abs(slow.Pause() - 4.0f) < 0.01f, "a reload of 2 seconds gets a pause of 4");
		check(slow.Update(1, Hands::kUp, false, FRAME) == Do::kLower && slow.Lowered(), "the gun goes down first");
		check(frames(5, Hands::kMoving, Do::kNothing) == 5, "it takes a moment");
		check(frames(14, Hands::kDown, Do::kNothing) == 14, "and stays there");
		check(frames(4, Hands::kDown, Do::kRaise) == 1 && !slow.Lowered(), "then it comes up");
		check(frames(4, Hands::kMoving, Do::kReload) == 0, "no reload before it is up");
		check(frames(4, Hands::kUp, Do::kReload) == 2, "the reload is asked for again if the game refuses");
		check(frames(1, Hands::kUp, Do::kNothing, true) == 1 && !slow.Active(), "and that was it");

		slow.Start(1, true, 3.0f);  // it took about a second to come up, so it stays down longer this time
		check(frames(28, Hands::kDown, Do::kRaise) == 0 && frames(6, Hands::kDown, Do::kRaise) == 1, "the time to raise the gun is part of the pause");
		slow.Stop();

		slow.Start(1, false, 3.0f);
		frames(10, Hands::kDown, Do::kNothing);
		check(slow.Active() && frames(1, Hands::kMoving, Do::kNothing) == 1 && !slow.Active(), "a gun drawn early doesn't reload");
		slow.Start(1, false, 3.0f);
		check(slow.Update(2, Hands::kUp, false, FRAME) == Do::kNothing && !slow.Active(), "nor does another gun");
		slow.Start(2, false, 2.0f);
		check(std::abs(slow.Pause() - SlowReload::USUAL_SECONDS) < 0.01f, "a gun that wasn't reloaded yet gets a guess");
		slow.Start(1, false, 3.0f);
		check(frames(200, Hands::kUp, Do::kRaise) == 1 && !slow.Active(), "a gun that never goes down doesn't get stuck");

		SlowReload views;
		views.Start(1, false, 1.1f, true);
		check(std::abs(views.Pause() - SlowReload::RAISE_THIRD_PERSON_SECONDS) < 0.01f, "third person has its own time to raise the gun");
		views.Start(1, false, 1.1f);
		check(std::abs(views.Pause() - SlowReload::RAISE_FIRST_PERSON_SECONDS) < 0.01f, "and first person keeps its own");
	}
	return failures;
}
