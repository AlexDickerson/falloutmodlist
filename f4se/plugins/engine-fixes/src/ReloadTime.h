#pragma once

#include <algorithm>
#include <cmath>
#include <optional>
#include <string_view>

// Which events of a reload clip come too late, and what is done instead. No game types, so it is tested without the game.
namespace ReloadTime
{
	// An event this close to the end counts as at the end. Kept tight: guns with 0.07 s to spare are left alone.
	inline constexpr float AT_END{ 0.01f };
	inline constexpr float LEAD{ 0.3f };  // how long before the end a moved event fires

	inline constexpr float SWAP_GAP{ 0.1f };  // reloadEnd this soon after initiateStart changes places with it

	// Event names in any case. a_name is in lower case.
	inline bool Is(std::string_view a_event, std::string_view a_name)
	{
		const auto lower = [](char a_c) { return a_c >= 'A' && a_c <= 'Z' ? static_cast<char>(a_c + 32) : a_c; };
		return std::ranges::equal(a_event, a_name, {}, lower);
	}

	// When a trigger fires, counted from the start, as the game reads it.
	inline float At(float a_time, bool a_fromEnd, float a_length)
	{
		return std::clamp(a_fromEnd ? a_length + a_time : a_time, 0.0f, std::max(a_length, 0.0f));
	}

	// Whether initiateStart, from which on the player can fire, comes before reloadEnd by no more than SWAP_GAP. Triggers
	// of one frame fire in the order of their list, so at the same time the places in the list decide.
	inline bool Swap(float a_initiateStart, std::size_t a_startIndex, float a_reloadEnd, std::size_t a_endIndex)
	{
		const auto gap = a_reloadEnd - a_initiateStart;
		return gap <= SWAP_GAP && (gap > 0.0f || (gap == 0.0f && a_startIndex < a_endIndex));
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
