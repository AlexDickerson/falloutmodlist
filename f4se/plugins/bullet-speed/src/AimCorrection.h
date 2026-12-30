#pragma once

#include "Speed.h"

namespace AimCorrection
{
	inline float Speed(float speed, float factor)
	{
		return speed * factor;
	}
}
