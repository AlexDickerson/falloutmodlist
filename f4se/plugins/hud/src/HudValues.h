#pragma once

#include "Implant.h"
#include "Meters.h"

#include <algorithm>
#include <cstdio>
#include <format>
#include <string>
#include <vector>

namespace Draw
{
	struct Follower
	{
		std::string name;
		double      health{ 1.0 };  // as a share of the most they can have now
		double      points{ 1.0 };
		bool        robot{ false };

		bool operator==(const Follower&) const = default;
	};
}

namespace HudValues
{
	inline float Health(float now, float most)
	{
		return most > 0.0f ? now / most : 1.0f;
	}

	inline double Share(float now, float most)
	{
		return std::clamp(now / most, 0.0f, 1.0f);
	}

	inline bool ShowFollowers(const std::vector<Draw::Follower>& followers, bool fight)
	{
		bool shows = fight;
		for (const auto& follower : followers) {
			shows = shows || follower.health < Meters::FULL;
		}
		return shows && !followers.empty();
	}

	inline double RoundsX(double roundsX, double left, double right, double size)
	{
		return std::min({ roundsX, left - 5.0, right - Text::Width("000", size) - 5.0 });
	}

	inline double MarksWidth(bool legendary, bool favorite, bool searched, bool better)
	{
		return 13.0 * (legendary + favorite + searched + better);
	}

	inline std::string Modules(const Implant::State& implant)
	{
		std::string modules;
		for (std::size_t i = 0; i < Implant::LIST.size(); ++i) {
			const auto& module = Implant::LIST[i];
			if (implant.found & module.gives) {
				modules += std::format("{}{{\"id\":{},\"name\":\"{}\",\"what\":\"{}\",\"fitted\":{}}}", modules.empty() ? "" : ",",
					i + 1, module.title, module.what, (implant.fitted & module.gives) != 0);
			}
		}
		return modules;
	}

	inline std::string Panel(bool on, int slots, bool swap, const std::string& modules)
	{
		return std::format("{{\"on\":{},\"slots\":{},\"swap\":{},\"modules\":[{}]}}", on, slots, swap, modules);
	}

	inline bool ReadSwap(const char* a_name, const char* a_text, int& out, int& in)
	{
		return a_name && a_text && std::string_view{ a_name } == "swap" && std::sscanf(a_text, "%d %d", &out, &in) == 2;
	}
}
