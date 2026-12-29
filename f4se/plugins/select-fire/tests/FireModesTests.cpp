#include "SavedChoices.h"

#include <map>
#include <optional>

namespace
{
	struct Record
	{
		mutable unsigned next{ 0 };
		unsigned words{ 5 };
		std::uint32_t count{ 2 };

		template <class T>
		std::size_t ReadRecordData(T& a_value) const
		{
			if (next >= words) {
				return 0;
			}
			a_value = static_cast<T>(next ? next % 3 + 1 : count);
			++next;
			return sizeof(T);
		}

		std::optional<std::uint32_t> ResolveFormID(std::uint32_t a_id) const { return a_id + 10; }
	};
}

#include "Burst.h"
#include "FireModes.h"
#include "Rates.h"
#include "SoundList.h"

#include <algorithm>
#include <cstdio>

namespace
{
	int failures = 0;

	void Check(bool a_ok, const char* a_what)
	{
		if (!a_ok) {
			std::printf("FAILED: %s\n", a_what);
			++failures;
		}
	}

	void TestSelector()
	{
		using FireModes::Mode;
		using FireModes::Selector;

		// The end of the lever that is farthest from the number.
		const auto tip = [](const std::vector<Shapes::Shape>& a_shapes) { return *std::ranges::min_element(a_shapes[0].contours[0]); };

		Check(FireModes::Draw({}).empty(), "nothing to select, nothing to see");

		const auto semi = FireModes::Draw({ Mode::kSemiAuto });
		const auto full = FireModes::Draw({ Mode::kFullAuto });
		Check(semi.size() == 3 && full.size() == 3, "a lever and two marks");
		Check(semi[1].contours.size() == 1 && semi[2].contours.size() == 5, "one bullet for semi-auto, five for full auto");
		Check(semi[1].alpha == 1.0 && semi[2].alpha < 1.0, "full auto is dimmed in semi-auto");
		Check(full[1].alpha < 1.0 && full[2].alpha == 1.0, "semi-auto is dimmed in full auto");
		Check(tip(semi)[1] < tip(full)[1], "the lever points up for semi-auto and down for full auto");

		const auto semi3 = FireModes::Draw({ Mode::kSemiAuto, true });
		const auto burst3 = FireModes::Draw({ Mode::kBurst, true });
		const auto full3 = FireModes::Draw({ Mode::kFullAuto, true });
		Check(burst3.size() == 4, "a third mark for burst");
		Check(burst3[2].contours.size() == 4, "three bullets and a line under them");
		Check(burst3[1].alpha < 1.0 && burst3[2].alpha == 1.0 && burst3[3].alpha < 1.0, "only burst is lit");
		Check(full[1].contours == full3[1].contours && full[2].contours == full3[3].contours, "semi-auto and full auto look the same with and without burst");
		Check(tip(semi3)[1] < tip(burst3)[1] && tip(burst3)[1] < tip(full3)[1], "the lever goes down one mark at a time");

		const auto burstOnly = FireModes::Draw({ Mode::kBurst, true, false });
		Check(burstOnly.size() == 3 && burstOnly[2].alpha == 1.0, "burst takes the place of full auto");

		const auto burst2 = FireModes::Draw({ Mode::kBurst, true, true, 2 });
		Check(burst2[2].contours.size() == 3, "two bullets and a line under them");
		std::vector all{ semi, full, semi3, burst3, full3, burstOnly };
		for (int rounds = 2; rounds <= 15; ++rounds) {
			all.push_back(FireModes::Draw({ Mode::kBurst, true, true, rounds }));
			all.push_back(FireModes::Draw({ Mode::kBurst, true, false, rounds }));
			Check(rounds == 2 || Selector{ Mode::kBurst, true, true, rounds } != Selector{ Mode::kBurst, true, true, 2 }, "another length is drawn anew");
			for (int other = 2; other < rounds; ++other) {
				Check(all.back()[2].contours != FireModes::Draw({ Mode::kBurst, true, false, other })[2].contours, "every length looks different");
			}
		}

		// Overlapping contours would leave holes.
		for (int digit = 0; digit <= 9; ++digit) {
			const auto strokes = FireModes::Digit(digit, 0.0, 0.0, 1.0);
			for (std::size_t i = 0; i < strokes.size(); ++i) {
				for (std::size_t j = 0; j < i; ++j) {
					const auto &a = strokes[i], &b = strokes[j];
					Check(a[0][0] >= b[2][0] || b[0][0] >= a[2][0] || a[0][1] >= b[2][1] || b[0][1] >= a[2][1], "the strokes of a digit don't overlap");
				}
			}
		}

		for (const auto& shapes : all) {
			for (const auto& shape : shapes) {
				for (const auto& contour : shape.contours) {
					for (const auto& [x, y] : contour) {
						Check(x <= FireModes::RIGHT && y >= FireModes::TOP && y <= FireModes::BOTTOM, "clear of the number and its line");
					}
				}
			}
			double bottom = 0.0;
			for (std::size_t mark = 1; mark < shapes.size(); ++mark) {
				double top = FireModes::BOTTOM;
				double end = 0.0;
				for (const auto& contour : shapes[mark].contours) {
					Check(std::ranges::max(contour)[0] < tip(shapes)[0], "the lever doesn't touch the marks");
					for (const auto& point : contour) {
						top = std::min(top, point[1]);
						end = std::max(end, point[1]);
					}
				}
				Check(top > bottom, "the marks don't touch each other");
				bottom = end;
			}
		}

		Check(FireModes::Next({ Mode::kSemiAuto }) == Mode::kFullAuto && FireModes::Next({ Mode::kFullAuto }) == Mode::kSemiAuto, "two modes");
		Check(FireModes::Next({ Mode::kSemiAuto, true }) == Mode::kBurst && FireModes::Next({ Mode::kBurst, true }) == Mode::kFullAuto, "burst comes between them");
		Check(FireModes::Next({ Mode::kBurst, true, false }) == Mode::kSemiAuto, "no full auto to go to");

		const auto two = [](Mode a_mode) { return FireModes::Selector{ a_mode, false, true, 3, true }; };
		Check(FireModes::Next(two(Mode::kSemiAuto)) == Mode::kFullAuto && FireModes::Next(two(Mode::kFullAuto)) == Mode::kFastAuto &&
				  FireModes::Next(two(Mode::kFastAuto)) == Mode::kSemiAuto,
			"semi, slow, fast");
		for (const auto mode : { Mode::kSemiAuto, Mode::kFullAuto, Mode::kFastAuto }) {
			const auto shapes = FireModes::Draw(two(mode));
			Check(shapes.size() == 4, "a lever and three marks");
			Check(std::ranges::count_if(shapes, [](const auto& a_shape) { return a_shape.alpha == 1.0; }) == 2, "the lever and one mark are lit");
			Check(shapes.size() == 4 && shapes[2].contours.size() == 5 && shapes[3].contours.size() == 7, "only the fast one has chevrons");
		}

		const auto noSemi = [](Mode a_mode) { return FireModes::Selector{ a_mode, false, true, 3, true, false }; };
		Check(FireModes::Next(noSemi(Mode::kFullAuto)) == Mode::kFastAuto && FireModes::Next(noSemi(Mode::kFastAuto)) == Mode::kFullAuto, "slow and fast only");
		for (const auto mode : { Mode::kFullAuto, Mode::kFastAuto }) {
			const auto shapes = FireModes::Draw(noSemi(mode));
			Check(shapes.size() == 3 && shapes[1].contours.size() == 5 && shapes[2].contours.size() == 7, "a lever and two marks");
			Check(std::ranges::count_if(shapes, [](const auto& a_shape) { return a_shape.alpha == 1.0; }) == 2, "the lever and one mark are lit");
		}
	}

	void TestRates()
	{
		const auto line = Rates::Parse("g11.esp|000F99|4.67\r");
		Check(line && line->plugin == "g11.esp" && line->record == 0xF99 && line->factor == 4.67f, "a line of the list");
		for (const auto bad : { "", "# g11.esp|000F99|2", "g11.esp|000F99", "g11.esp|xyz|2", "g11.esp|000F99|0", "g11.esp|000F99|50", "|000F99|2", "g11.esp|000F99|2x" }) {
			Check(!Rates::Parse(bad), "not a line of the list");
		}

		Rates::Speeds speeds;
		const int     gun = 0;
		Check(speeds.Apply(&gun, 1.25f, 1.0f) == 1.25f, "an unchanged gun stays");
		Check(speeds.Apply(&gun, 1.25f, 4.0f) == 5.0f, "raised for burst");
		Check(speeds.Apply(&gun, 5.0f, 4.0f) == 5.0f, "never raised twice");
		Check(speeds.Apply(&gun, 5.0f, 1.0f) == 1.25f, "and put back");
		Check(speeds.Apply(&gun, 1.25f, 4.0f) == 5.0f, "raised again");
		Check(speeds.Apply(&gun, 1.5f, 4.0f) == 6.0f, "a gun that was built anew starts from its new speed");
		Check(speeds.Apply(&gun, 6.0f, 1.31f) == 1.5f * 1.31f, "from one factor to another, both from its own speed");
	}

	// Plays a gun that fires every a_interval seconds for as long as the game thinks the trigger is down.
	// The release reaches the gun a_delay frames late. Returns the rounds fired.
	int Fire(Burst::Trigger& a_trigger, float a_heldSeconds, float a_interval, int a_delay = 1, int a_loaded = 30, int a_rounds = 3)
	{
		constexpr float FRAME{ 1.0f / 60.0f };
		static float    now = 100.0f;

		int   fired = 0;
		int   releases = 0;
		int   stopIn = -1;
		bool  down = false;
		float nextShot = 0.0f;
		now += 1.0f;
		const float start = now;
		const int   heldFrames = static_cast<int>(a_heldSeconds / FRAME);
		for (int frame = 0; frame < 180; ++frame, now = start + frame * FRAME) {
			bool up = false;
			if (frame == 0) {
				if (a_trigger.Press(now, a_rounds)) {
					down = true;
					nextShot = now + 0.03f;
				}
			} else if (frame < heldFrames) {
				Check(!a_trigger.Hold() || down, "the game doesn't hear of a trigger it was told is up");
			} else if (frame == std::max(heldFrames, 1)) {
				up = a_trigger.Release();
			}
			up = a_trigger.Update(now, false) || up;
			if (up) {
				++releases;
				stopIn = a_delay;
			}
			if (stopIn >= 0 && stopIn-- == 0) {
				down = false;
			}
			if (down && now >= nextShot && fired < a_loaded) {
				nextShot += a_interval;
				fired += a_trigger.Shot(now);
			}
		}
		Check(releases == 1, "the trigger goes up once");
		return fired;
	}

	void TestTrigger()
	{
		constexpr float RPM_900{ 60.0f / 900.0f };
		constexpr float RPM_2100{ 60.0f / 2100.0f };

		Burst::Trigger trigger;
		Check(Fire(trigger, 0.05f, RPM_900) == 3, "a tap fires the whole burst");
		Check(Fire(trigger, 2.0f, RPM_900) == 3, "holding the trigger fires one burst");
		Check(Fire(trigger, 2.0f, RPM_2100, 4) == 3, "no extra round when the release is late");
		Check(Fire(trigger, 2.0f, 0.2f) == 3, "a slow gun");
		Check(Fire(trigger, 2.0f, RPM_900, 1, 2) == 2, "the magazine runs dry");
		Check(Fire(trigger, 0.05f, RPM_900, 1, 0) == 0, "an empty gun");
		Check(Fire(trigger, 0.05f, RPM_900) == 3, "the next burst is a full one");
		for (int rounds = 2; rounds <= 15; ++rounds) {
			Check(Fire(trigger, 0.05f, RPM_900, 1, 30, rounds) == rounds, "a burst of any length");
			Check(Fire(trigger, 2.5f, RPM_2100, 4, 30, rounds) == rounds, "and on a fast gun");
		}

		trigger.Reset();
		Check(trigger.Press(1.0f, 3) && trigger.Shot(1.0f), "first shot");
		Check(trigger.Firing(), "a burst goes on between two shots");
		Check(!trigger.Press(1.05f, 3), "a pull during the burst does nothing");
		Check(trigger.Shot(1.1f) && trigger.Hold() && trigger.Shot(1.2f) && !trigger.Hold(), "until the burst is over");
		Check(trigger.Update(1.2f, false) && !trigger.Update(1.21f, false), "then the trigger goes up, once");
		Check(!trigger.Firing(), "the burst is over while the trigger is still held");
		Check(!trigger.Release(), "the game already knows");

		trigger.Reset();
		trigger.Press(1.0f, 3);
		Check(!trigger.Update(3.0f, true) && trigger.Hold(), "holding the trigger waits for a reload");
		trigger.Shot(3.1f);
		Check(trigger.Update(3.12f, true), "a reload ends the burst");
		Check(trigger.Shot(3.13f), "only a full burst holds back shots");

		// Everything that isn't a burst goes through untouched.
		trigger.Reset();
		Check(trigger.Hold() && trigger.Release() && trigger.Shot(5.0f) && !trigger.Update(5.0f, true), "no burst, no change");
	}

	void TestSinglePulls()
	{
		Burst::SinglePulls single;
		Check(!single.Shot(), "no pull, no shot");
		single.Press(1.0f);
		Check(single.Shot() && !single.Shot(), "one round for a pull");
		single.Press(1.2f);
		single.Press(1.3f);
		Check(single.Shot() && single.Shot() && !single.Shot(), "a pull can wait for the shot before it");
		single.Press(2.0f);
		single.Press(9.0f);
		Check(single.Shot() && !single.Shot(), "an old pull that never fired is forgotten");
		single.Press(10.0f);
		Check(single.Shot(), "the trigger can be held for a while first");
		single.Press(0.5f);
		Check(single.Shot() && !single.Shot(), "the clock starts again with another game");
	}

	void TestSoundList()
	{
		const auto two = SoundList::Parse("HK_UMP.esp|809,  My Gun - B.esp | 00001A ");
		Check(two.size() == 2 && two[0].plugin == "HK_UMP.esp" && two[0].record == 0x809, "the first sound");
		Check(two.size() == 2 && two[1].plugin == "My Gun - B.esp" && two[1].record == 0x1A, "spaces around the parts don't matter");
		Check(SoundList::Parse("").empty(), "no sound");
		const auto one = SoundList::Parse("A.esp, |5, B.esp|, C.esp|xyz, D.esp|7,");
		Check(one.size() == 1 && one[0].plugin == "D.esp", "what can't be read is left out");
	}
}

int main()
{
	std::map<std::uint32_t, std::uint8_t> choices;
	const auto load = [&](Record a_record, std::uint32_t a_length = 14) {
		return SavedChoices::Read(a_record, a_length, choices, [](std::uint8_t a_mode) { return a_mode; });
	};
	Check(load({}) && choices.size() == 2 && choices.at(12) == 3, "two saved choices resolve");
	Check(!load({ 0, 4 }) && choices.empty(), "missing final value leaves nothing to save");
	Check(!load({ 0, 0 }) && !load({}, 4) && !load({ 0, 5, 65537 }, 4 + 65537 * 5), "missing or impossible count");

	TestSelector();
	TestRates();
	TestTrigger();
	TestSinglePulls();
	TestSoundList();
	return failures;
}
