#pragma once

#include <algorithm>
#include <cmath>
#include <numbers>

namespace FlashGeometry
{
	inline float Radius(float radius, float amount)
	{
		return std::max(1.0f, radius * std::sqrt(amount));
	}

	struct Tilt
	{
		float forward;
		float up;
	};

	inline Tilt Rotate(float tilt, float scale)
	{
		const float angle = tilt * std::numbers::pi_v<float> / 180.0f;
		return { std::cos(angle) * scale, std::sin(angle) * scale };
	}
}
