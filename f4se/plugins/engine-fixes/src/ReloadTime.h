#pragma once

#include <algorithm>
#include <cmath>
#include <optional>
#include <string_view>

// Which event of a reload clip is too late, and where it goes instead. No game types, so it is tested without the game.
namespace ReloadTime
{
	// An event this close to the end counts as at the end. Kept tight: guns with 0.07 s to spare are left alone.
	inline constexpr float AT_END{ 0.01f };
	inline constexpr float LEAD{ 0.3f };  // how long before the end a moved event fires

	inline bool IsReloadComplete(std::string_view a_name)
	{
		const auto lower = [](char a_c) { return a_c >= 'A' && a_c <= 'Z' ? static_cast<char>(a_c + 32) : a_c; };
		return std::ranges::equal(a_name, std::string_view{ "reloadcomplete" }, {}, lower);
	}

	// a_time is a trigger's time as the clip holds it, counted from the end if a_fromEnd. a_length is what the clip plays.
	// Returns the trigger's new time, in the same terms.
	inline std::optional<float> Move(float a_time, bool a_fromEnd, float a_length)
	{
		if (!std::isfinite(a_time) || !std::isfinite(a_length) || a_length <= LEAD) {
			return std::nullopt;
		}
		const auto at = a_fromEnd ? a_length + a_time : a_time;
		if (at < a_length - AT_END) {
			return std::nullopt;
		}
		return a_fromEnd ? -LEAD : a_length - LEAD;
	}
}
