#pragma once

#include "Rules.h"

namespace Aim
{
	using Rules::Vector;

	// Visual fallback only. The ray itself still checks the full loaded range.
	inline constexpr float SKY_DISTANCE{ 180.0f };

	inline bool Unit(Vector a_v, Vector& a_out)
	{
		const auto length = std::sqrt(a_v.Dot(a_v));
		if (!std::isfinite(length) || length < 0.0001f) {
			return false;
		}
		a_out = a_v * (1.0f / length);
		return true;
	}

	// Player heading is clockwise from north and positive pitch looks down.
	inline Vector Forward(float a_heading, float a_pitch)
	{
		const auto flat = std::cos(a_pitch);
		return { std::sin(a_heading) * flat, std::cos(a_heading) * flat, -std::sin(a_pitch) };
	}

	// A gun turned aside in an animation follows its muzzle. Never fold it back towards the eye.
	inline bool CanConverge(Vector a_barrel, Vector a_ray)
	{
		Vector barrel{}, ray{};
		return Unit(a_barrel, barrel) && Unit(a_ray, ray) && barrel.Dot(ray) > 0.8f;
	}

	struct Frame
	{
		Vector x, y, z;

		Vector Local(Vector a_delta) const { return { x.Dot(a_delta), y.Dot(a_delta), z.Dot(a_delta) }; }
		Vector World(Vector a_local) const { return x * a_local.x + y * a_local.y + z * a_local.z; }
	};

	// Rotate from the model's Y axis without rolling the beam around it. Always start from
	// the model frame, never from the previous frame's correction.
	inline bool Orient(Vector a_direction, Frame& a_frame)
	{
		Vector y{};
		if (!Unit(a_direction, y) || y.y <= 0.0f) {
			return false;
		}
		const auto k = 1.0f / (1.0f + y.y);
		const auto xz = -y.x * y.z * k;
		a_frame = { { 1.0f - y.x * y.x * k, -y.x, xz }, y, { xz, -y.z, 1.0f - y.z * y.z * k } };
		return true;
	}

	constexpr bool ExtraBeam(std::string_view a_parent, std::string_view a_name)
	{
		return (a_parent == "Beam" && a_name == "Beam:0") ||
		       (a_parent == "LaserSightBeam" && a_name == "Cylinder") ||
		       (a_parent == "LaserSightBeam2" && a_name == ":24") ||
		       (a_parent == "LaserSightBeam3" && a_name == ":36");
	}

	constexpr bool ExtraDot(std::string_view a_parent, std::string_view a_name)
	{
		return (a_parent == "Beam" && (a_name == "LaserDot:0" || a_name == "TritiumDot:0")) ||
		       (a_parent == "LaserSightBeam2" && a_name == ":32") ||
		       (a_parent == "LaserSightBeam3" && a_name == ":44");
	}
}
