#pragma once

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <unordered_map>

namespace ArmorRules
{
	inline float SneakScale(std::int64_t percent)
	{
		return static_cast<float>(std::clamp<std::int64_t>(percent, 0, 100)) / 100.0f;
	}

	using Clock = std::chrono::steady_clock;
	using Recent = std::unordered_map<std::uint32_t, Clock::time_point>;

	inline bool RecentlyEnforced(Recent& last, std::uint32_t actor, Clock::time_point now)
	{
		std::erase_if(last, [&](const auto& a_entry) { return now - a_entry.second > std::chrono::seconds(2); });
		return !last.try_emplace(actor, now).second;
	}
}
