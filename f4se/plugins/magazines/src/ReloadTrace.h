#pragma once

#include "Tracker.h"

// A snapshot, never a decision. A delayed start can still follow the release.
namespace ReloadTrace
{
	inline const char* AtRelease(const Tracker::Gun& a_gun, Tracker::Step::Kind a_step, bool a_checked, bool a_retry)
	{
		if (a_step == Tracker::Step::Kind::kSwitch) {
			return "different ammo selected";
		}
		if (a_gun.loaded >= a_gun.capacity) {
			return "already full";
		}
		if (a_gun.carried <= a_gun.loaded) {
			return "no reserve of current ammo";
		}
		if (a_step == Tracker::Step::Kind::kRefuse) {
			return "no fuller spare";
		}
		if (a_checked) {
			return "game reached ammo check but no reload observed at release";
		}
		return a_retry ? "game skipped ammo check, retry pending" : "game skipped ammo check, retry disabled";
	}
}
