#pragma once

#include <algorithm>

enum class Icon
{
	None,
	Blocked,  // armor stopped the shot
	Pierced   // there was armor, but the ammo's piercing removed all of it
};

// What the player's hits on one enemy added up to. The pellets of a shotgun arrive as separate hits, so one bare
// spot or one armored spot doesn't decide for the whole blast.
struct Hits
{
	float damage{ 0.0f };        // before armor
	float dealt{ 0.0f };         // what got through
	float threshold{ 0.0f };     // armor in the way
	float metThreshold{ 0.0f };  // what piercing left of it
	float minimumShare{ 0.0f };  // what always gets through

	// a_blockedShare: the shot counts as blocked if at most this share of it got through.
	Icon Verdict(float a_blockedShare) const
	{
		if (damage <= 0.0f || threshold <= 0.0f) {
			return Icon::None;
		}
		if (metThreshold <= 0.0f) {
			return Icon::Pierced;
		}
		// a cutoff below the minimum would never be reached
		constexpr float rounding = 0.001f;
		return dealt / damage <= std::max(a_blockedShare, minimumShare) + rounding ? Icon::Blocked : Icon::None;
	}
};
