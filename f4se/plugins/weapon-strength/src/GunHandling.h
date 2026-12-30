#pragma once

#include <algorithm>
#include <string_view>

namespace GunHandling
{
	inline bool LongGun(std::string_view type)
	{
		return type != "pistol" && type != "magnum" && type != "smg";
	}

	inline float Requirement(float base, float less)
	{
		return std::max(base - less, 0.0f);
	}

	inline float Drift(bool aiming, float idle, float extra, bool sneaking, float crouched)
	{
		const float sway = aiming ? idle + extra : 0.0f;
		return sneaking ? sway * crouched : sway;
	}
}
