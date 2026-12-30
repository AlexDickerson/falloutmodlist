#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>

namespace StatLimits
{
	inline std::uint32_t StartingPoints(float points)
	{
		return static_cast<std::uint32_t>(std::max(points, 7.0f));
	}

	inline float Drain(float rate, float seconds, float left)
	{
		return std::min(rate * seconds, left);
	}

	inline bool KeepReload(float now, float wanted, float plain, float written)
	{
		const auto same = [](float a_left, float a_right) { return std::abs(a_left - a_right) < 0.0005f; };
		return same(now, wanted) || (!same(now, plain) && !same(now, written));
	}
}
