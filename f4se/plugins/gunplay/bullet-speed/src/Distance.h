#pragma once

#include <algorithm>
#include <cmath>

struct Point
{
	float x{ 0.0f };
	float y{ 0.0f };
	float z{ 0.0f };
};

// How far a projectile has flown when it hits something during a step. a_before is the distance before the step, a_step the
// length of the whole step, which goes on past the thing that was hit.
inline float DistanceAtImpact(float a_before, float a_step, const Point& a_start, const Point& a_impact)
{
	const float flown = std::hypot(a_impact.x - a_start.x, a_impact.y - a_start.y, a_impact.z - a_start.z);
	return a_before + std::clamp(flown, 0.0f, std::max(a_step, 0.0f));
}
