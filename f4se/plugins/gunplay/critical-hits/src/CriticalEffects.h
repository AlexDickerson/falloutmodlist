#pragma once

#include <algorithm>

namespace CriticalEffects
{
	inline float Chance(float chance, bool ours, float luck)
	{
		return ours ? chance + luck : chance;
	}

	inline float Refill(float spent, float points)
	{
		return std::min(spent, points);
	}

	inline float LimbDamage(float damage, float pellets)
	{
		return damage / std::max(1.0f, pellets);
	}

	inline float CoverDuration(float duration, float now, float started, float left)
	{
		return std::max(duration, now - started + left);
	}
}
