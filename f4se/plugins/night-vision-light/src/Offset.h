#pragma once

#include <algorithm>
#include <cmath>

namespace Offset
{
	constexpr float unitsPerCm = 0.70f;
	constexpr float clearance = 2.0f;
	constexpr float lead = 4.0f;
	constexpr float extra = clearance + lead;

	struct Vec
	{
		float x, y, z;

		float Length() const { return std::sqrt(x * x + y * y + z * z); }
		Vec operator*(float scale) const { return { x * scale, y * scale, z * scale }; }
		Vec operator+(Vec v) const { return { x + v.x, y + v.y, z + v.z }; }
	};

	// Remove projection scale so zoom and aspect ratio cannot move the lamp.
	inline Vec Axis(const float* row, float cm)
	{
		const Vec axis{ row[0], row[1], row[2] };
		const float length = axis.Length();
		return std::isfinite(length) && length > 1e-6f ? axis * (cm * unitsPerCm / length) : Vec{};
	}

	inline Vec Requested(const float matrix[4][4], float side, float up)
	{
		return Axis(matrix[0], side) + Axis(matrix[1], up);
	}

	// Start easing in before contact. Never smooth through a closing door.
	inline float Reach(float length, float fraction, float previous, float dt)
	{
		if (length <= 0 || !(fraction >= 0 && fraction <= 1)) {
			return 0;
		}
		const float gap = fraction * (length + extra) - clearance;
		const float safe = std::clamp(gap, 0.0f, length);
		const float zone = std::min(lead, length);
		const float t = std::clamp((length + zone - gap) / (2 * zone), 0.0f, 1.0f);
		const float target = std::min(safe, length - zone * t * t);
		const float rate = target < previous ? 32.0f : 12.0f;
		const float blend = 1 - std::exp(-std::clamp(dt, 0.0f, 0.05f) * rate);
		return std::clamp(previous + blend * (target - previous), 0.0f, safe);
	}
}
