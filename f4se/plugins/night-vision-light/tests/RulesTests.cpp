#include "Rules.h"

int main()
{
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
