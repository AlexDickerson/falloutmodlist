#pragma once

#include <cmath>

namespace ArmorPierce
{
	inline bool Valid(float a_pierce)
	{
		return std::isfinite(a_pierce) && a_pierce >= 0.0f;
	}

	inline void Apply(float& a_reduction, float a_pierce)
	{
		a_reduction += a_pierce;
	}
}
