#pragma once

#include <algorithm>
#include <string>
#include <string_view>

namespace NightRules
{
	struct Filters
	{
		bool night{};
		bool thermal{};

		// Keep the same names as Gun Lights. A separate thermal layer also wins.
		void Add(std::string_view a_id, bool a_stopped)
		{
			if (a_stopped) {
				return;
			}
			std::string name{ a_id };
			for (auto& c : name) {
				if (c >= 'A' && c <= 'Z') {
					c = static_cast<char>(c + ('a' - 'A'));
				}
			}
			const auto has = [&](std::string_view part) { return name.find(part) != name.npos; };
			// Thermal sights whose filter is a renamed copy of the night vision one (SR2.esp, CombinedArmsNV.esp). Gun
			// Lights keeps the same list.
			const bool hiddenThermal = name == "zd_scopenightvision_sr2" || name == "zd_scopenightvision_akm" ||
				name == "zd_scopenightvision_akm1" || name == "zd_scopenightvision_asvalexperimental";
			if (hiddenThermal) {
				thermal = true;
			} else if (!has("off")) {
				thermal |= has("thermal");
				night |= has("nightvision") || has("nvg") || has("_nv") || has("scopetargetingir");
			}
		}

		bool Wanted(bool a_enabled, bool a_playing, bool a_view) const
		{
			return a_enabled && a_playing && a_view && night && !thermal;
		}
	};
}
