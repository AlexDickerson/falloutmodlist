#pragma once

#include <cstdint>

namespace HitAmounts
{
	inline float BeforeArmor(float added, float share, float raw)
	{
		return share > 0.0f ? added / share : raw;
	}

	inline float GameShare(float game, float raw)
	{
		return raw > 0.0f ? game / raw : 1.0f;
	}

	inline float Stopped(float raw, float share)
	{
		return raw * (1.0f - share);
	}

	inline float ThresholdCount(std::uint32_t pellets, float hitsPerSecond)
	{
		return static_cast<float>(pellets) / hitsPerSecond;
	}
}
