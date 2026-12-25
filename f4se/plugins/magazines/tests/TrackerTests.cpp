#include "AutoReload.h"
#include "Icons.h"
#include "SlowReload.h"
#include "Tracker.h"

#include <cstdio>

int main()
{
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
		auto loose = gun;
		loose.spares = 0;
		check(!tracker.OutOfSpares(loose), "a gun without magazines never runs out of them");
	}
	{
		constexpr float FRAME = 0.1f;
		const auto      near = [](float a_left, float a_right) { return std::abs(a_left - a_right) < 0.001f; };
		// The game's variable, and Derived Stats, which multiplies what the game wrote.
		SlowReload slow;
		float      variable = 0.33f, plain = 1.0f, derived = 0.0f;
		const auto frames = [&](int a_count, float a_times, bool a_reloading) {
			for (int i = 0; i < a_count; ++i) {
				if (const auto speed = slow.Update(variable, plain, a_times, a_reloading, FRAME)) {
					variable = *speed;
				}
				if (near(variable, plain) || near(variable, derived)) {
					variable = derived = plain * 1.25f;
				}
			}
		};
		frames(3, 1.0f, false);
		check(near(variable, 1.25f), "a slow speed from a save is replaced");
		frames(10, 3.0f, true);
		check(near(variable, 1.25f), "nothing changes during a reload");
		frames(3, 3.0f, false);
		check(near(variable, 1.25f), "nor right after it");
		frames(10, 3.0f, false);
		check(near(variable, 1.25f / 3.0f), "then the next one is three times as slow");
		frames(10, 1.0f, true);
		check(near(variable, 1.25f / 3.0f), "and stays slow until it is over");
		frames(10, 1.0f, false);
		check(near(variable, 1.25f), "then it is normal again");
		frames(10, 3.0f, false);
		plain = variable = 0.8f;  // another gun
		frames(1, 3.0f, false);
		check(near(variable, 1.0f), "another gun starts at its own speed");
		frames(10, 3.0f, false);
		check(near(variable, 1.0f / 3.0f), "and is slowed from there");
	}
	return failures;
}
