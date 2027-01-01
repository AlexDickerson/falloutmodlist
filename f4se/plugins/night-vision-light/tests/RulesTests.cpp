#include "Offset.h"
#include "Rules.h"
#include "Switch.h"

int main()
{
	static_assert(Vision::Key(0) == 0 && Vision::Key(1) == 'Z' && Vision::Key(2) == 'B' &&
		Vision::Key(1.5f) == 0 && Vision::Key(9) == 0);
	constexpr std::array<std::uint32_t, 5> sources{ 1, 2, 3, 4, 5 };
	Vision::Choice choice;
	if (!choice.enabled || choice.Press(false) || !choice.enabled || Vision::Matches(0, {}, false) ||
		Vision::Matches(0x1E07A0, sources, false) || Vision::Matches(0x5D118, sources, false)) {
		return 21;
	}
	for (auto id : sources) {
		if (Vision::Matches(id, sources, true) || !Vision::Matches(id, sources, false)) {
			return 22;
		}
		for (int i = 0; i < 5; ++i) {
			if (!choice.Press(true) || choice.enabled || choice.Press(false) || choice.enabled) {
				return 23;
			}
			choice.Restore(1, 4, 0);
			if (choice.enabled || !choice.Press(true) || !choice.enabled) {
				return 24;
			}
		}
	}
	choice.Restore(2, 4, 0);
	if (!choice.enabled) {
		return 25;
	}
	choice.Restore(1, 0, 0);
	if (!choice.enabled) {
		return 26;
	}

	// Rolled camera with unequal projection scales.
	const float view[4][4]{ { 0, 0, 2, 100 }, { -3, 0, 0, -30 } };
	const auto mount = Offset::Requested(view, -40, 8);
	if (std::abs(mount.x + 5.6f) > 0.001f || mount.y != 0 || std::abs(mount.z + 28) > 0.001f ||
		Offset::Requested(view, 0, 0).Length() != 0) {
		return 7;
	}
	constexpr float dt = 1.0f / 60;
	for (const float length : { 0.7f, 8.0f, 40.0f }) {
		if (Offset::Reach(length, 0, length, dt) != 0 || Offset::Reach(length, -1, length, dt) != 0) {
			return 8;
		}
		const float wall = (length / 2 + Offset::clearance) / (length + Offset::extra);
		float reach = Offset::Reach(length, wall, length, dt);
		if (reach <= 0 || reach > length / 2 + 0.001f) {
			return 9;
		}
		const float next = Offset::Reach(length, 1, reach, dt);
		if (!(reach < next && next < length)) {
			return 10;
		}
		for (int i = 0; i < 90; ++i) {
			reach = Offset::Reach(length, 1, reach, dt);
		}
		if (std::abs(reach - length) > 0.001f) {
			return 11;
		}
	}
	for (const auto name : { "NightVision", "HelmetNVG", "MOD_NV", "ScopeTargetingIR" }) {
		Rules::Filters f;
		f.Add(name, true);
		f.Add("NightVisionOff", false);
		f.Add("ScopeTargeting", false);
		if (f.Wanted(true, true, true)) {
			return 1;
		}
		f.Add(name, false);
		f.Add("ThermalOff", false);
		f.Add("Thermal", true);
		if (!f.Wanted(true, true, true) || f.Wanted(false, true, true) ||
			f.Wanted(true, false, true) || f.Wanted(true, true, false)) {
			return 2;
		}
		f.Add("Thermal", false);
		if (f.Wanted(true, true, true)) {
			return 3;
		}
	}
	for (const auto name : { "zd_ScopeNightVision_SR2", "zd_ScopeNightVision_AKM", "zd_ScopeNightVision_AKM1",
			 "zd_ScopeNightVision_AsvalExperimental" }) {
		Rules::Filters sight;
		sight.Add("NightVision", false);
		sight.Add(name, false);
		if (sight.Wanted(true, true, true)) {
			return 5;
		}
	}
	Rules::Filters base;
	base.Add("zd_ScopeNightVision", false);
	if (!base.Wanted(true, true, true)) {
		return 6;
	}
	Rules::Filters f;
	f.Add("ThermalNVG", false);
	f.Add("NightVision", false);
	return f.Wanted(true, true, true) ? 4 : 0;
}
