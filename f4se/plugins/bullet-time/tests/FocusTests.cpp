#include "Focus.h"
#include "GunFamilies.h"

#include <cmath>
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

	const Speeds bolt{ 0.4f, 0.4f, 15.0f };
	const auto   frame = [&](bool a_wanted, bool a_aiming, float a_points, float a_seconds = 0.1f) {
		return Focus::Input{ a_wanted, a_aiming, false, bolt, a_points, a_seconds };
	};

	{
		Focus focus;
		check(!focus.Update(frame(false, true, 100)).speeds, "aiming alone does nothing");
		check(!focus.Update(frame(true, false, 100)).speeds, "the key alone does nothing");
		const auto first = focus.Update(frame(true, true, 100));
		check(first.speeds == bolt && first.cost == 0.0f, "starts at the gun's speeds, free on the first frame");
		check(std::abs(focus.Update(frame(true, true, 100)).cost - 1.5f) < 0.001f, "costs points by real time");
		check(!focus.Update(frame(false, true, 98)).speeds, "letting go ends it");
		check(focus.Update(frame(true, true, 98)).speeds.has_value(), "can start again after letting go");
	}
	{
		Focus focus;
		focus.Update(frame(true, true, 100));
		check(focus.Update(frame(true, false, 100)).speeds.has_value(), "a short gap in aiming is ignored");
		check(focus.Update(frame(true, true, 100)).speeds.has_value(), "aiming again resets the gap");
		focus.Update(frame(true, false, 100));
		focus.Update(frame(true, false, 100));
		check(!focus.Update(frame(true, false, 100)).speeds, "lowering the gun ends it");
		check(!focus.Update(frame(true, false, 100)).speeds, "and it stays ended");
	}
	{
		Focus focus;
		check(!focus.Update(frame(true, true, 5)).speeds, "too few points to start");
		focus.Update(frame(true, true, 50));
		const auto last = focus.Update(frame(true, true, 1));
		check(!last.speeds && last.cost == 1.0f, "ends when the points run out, and takes only what is left");
		check(!focus.Update(frame(true, true, 100)).speeds, "needs the key let go after running out");
		focus.Update(frame(false, true, 100));
		check(focus.Update(frame(true, true, 100)).speeds.has_value(), "works again after that");
	}
	{
		Focus focus;
		focus.Update(frame(true, true, 100));
		auto blocked = frame(true, true, 100);
		blocked.blocked = true;
		check(!focus.Update(blocked).speeds, "V.A.T.S. ends it");
		auto shotgun = frame(true, true, 100);
		shotgun.gun.reset();
		check(!focus.Update(shotgun).speeds, "a gun without slowdown does nothing");
		focus.Update(frame(true, true, 100));
		focus.Interrupt();
		check(!focus.Update(frame(true, true, 100)).speeds, "an interruption needs the key let go");
		auto free = frame(true, true, 0);
		free.gun->costPerSecond = 0.0f;
		Focus noCost;
		noCost.minimumToStart = 0.0f;
		noCost.Update(free);
		check(noCost.Update(free).speeds.has_value(), "no cost means no end");
	}
	{
		std::istringstream file("# comment\r\n\r\nm1garand.esp|000F99|semi|M1 Garand\r\nfallout4.esm|04F46A|bolt\nbroken|xyz|semi|a\nno fields\n");
		const auto         guns = GunFamilies::Read(file);
		check(guns.size() == 2, "skips comments, blank and broken lines");
		check(guns.size() == 2 && guns[0].plugin == "m1garand.esp" && guns[0].formID == 0xF99 && guns[0].family == "semi", "reads a line");
		check(guns.size() == 2 && guns[1].formID == 0x4F46A && guns[1].family == "bolt", "the name is optional");
	}
	{
		Focus focus;
		const auto tick = [&](bool a_down, bool a_toggle = true, float a_points = 100.0f) {
			return focus.Update(frame(focus.IsWanted(a_down, a_toggle, true), true, a_points)).speeds.has_value();
		};
		check(tick(true) && tick(true) && tick(false), "one toggle survives holding and releasing");
		check(!tick(true) && !tick(false), "the second press ends slowdown");
		check(tick(true) && !tick(false, true, 1.0f), "toggle on again and exhaust action points");
		check(tick(true), "a fresh press restarts after exhaustion");
		check(!tick(false, false) && tick(true, false), "hold follows the key");
		check(!tick(false) && tick(true), "a hold does not consume the next toggle");
		focus.ResetInput(true);
		check(!tick(true) && !tick(false) && tick(true), "loading with the key held needs a new press");
		focus.ResetInput(false);
		check(!tick(false), "loading clears toggle intent");
		check(tick(true, false), "hold starts immediately");
		focus.ResetInput(true);
		check(!tick(true) && !tick(false) && tick(true), "switching to toggle during a hold needs a new press");
	}
	return failures;
}
