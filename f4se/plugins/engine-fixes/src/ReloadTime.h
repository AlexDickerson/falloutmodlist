#pragma once

#include <algorithm>
#include <array>
#include <cmath>
#include <optional>
#include <span>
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

	// The first person reload of the Remington 870 (Nexus 71711, "Alt 5 rounds reload") counts five shells as they go in
	// and the sixth only during the pump, so a shot in between leaves five. The clip has no name of its own in the game
	// (animationName is the graph's generic path), so it is known by its length and the times of its reloadComplete events.
	inline constexpr float                LAST_SHELL_LENGTH{ 5.3333f };
	inline constexpr std::array<float, 6> LAST_SHELL_COUNTS{ 0.6802f, 1.4281f, 2.1762f, 2.9242f, 3.6721f, 5.0f };
	inline constexpr float                LAST_SHELL_TO{ 3.75f };  // just after the fifth, so the list stays in order

	// a_counts are the times of a clip's reloadComplete events, counted from the start, in the order of its list. Returns
	// the new time of the last one if this is that clip and it hasn't been moved yet.
	inline std::optional<float> LastShell(std::span<const float> a_counts, float a_length)
	{
		const auto near = [](float a_value, float a_want) { return std::abs(a_value - a_want) < 0.002f; };
		if (!near(a_length, LAST_SHELL_LENGTH) || !std::ranges::equal(a_counts, LAST_SHELL_COUNTS, near)) {
			return std::nullopt;
		}
		return LAST_SHELL_TO;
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
