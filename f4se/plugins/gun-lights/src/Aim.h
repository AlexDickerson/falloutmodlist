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

	// Intersect the two screen centre planes and choose the half facing the camera's positive depth.
	inline bool ViewDirection(Vector a_right, Vector a_up, Vector a_depth, Vector& a_out)
	{
		Vector direction{};
		if (!Unit(a_right.Cross(a_up), direction)) {
			return false;
		}
		const float depth = direction.Dot(a_depth);
		if (!std::isfinite(depth) || std::abs(depth) < 1e-6f) {
			return false;
		}
		a_out = depth > 0.0f ? direction : direction * -1.0f;
		return true;
	}

	constexpr float PLAYER_RANGE = 30000.0f;
	constexpr float NPC_RANGE = 8000.0f;
	constexpr float NPC_DISTANCE = 4000.0f;

	constexpr bool Near(Vector a_offset)
	{
		return a_offset.Dot(a_offset) <= NPC_DISTANCE * NPC_DISTANCE;
	}

	constexpr float Smooth(float a_t)
	{
		const float t = std::clamp(a_t, 0.0f, 1.0f);
		return t * t * (3.0f - 2.0f * t);
	}

	// The inputs are unit vectors. Work in cosine space to avoid an acos on every frame.
	constexpr float Convergence(float a_cosine)
	{
		constexpr float FULL = 0.99619470f;  // cos 5 degrees
		constexpr float NONE = 0.96592583f;  // cos 15 degrees
		return Smooth((a_cosine - NONE) / (FULL - NONE));
	}

	struct Reload
	{
		float progress{ 1.0f };

		float Update(bool a_reloading, float a_seconds)
		{
			const float step = std::max(0.0f, a_seconds) / 0.15f;
			progress = std::clamp(progress + (a_reloading ? -step : step), 0.0f, 1.0f);
			return Smooth(progress);
		}
	};

	// Closing the loading screen alone is not evidence that the player has new 3D.
	struct Gate
	{
		bool loading{ false };
		bool ready{ false };

		void Screen(bool a_open)
		{
			loading = a_open;
			ready = false;
		}

		void PlayerUpdated() { ready = !loading; }
		bool CanPlace(bool a_paused) const { return ready && !a_paused; }
	};

	// Spread one snapshot over a second. Bound work even on slow frames.
	struct Sweep
	{
		float       elapsed{ 1.0f };
		std::size_t next{ 0 };

		bool Begin(std::size_t a_count)
		{
			if (elapsed < 1.0f || next < a_count) {
				return false;
			}
			elapsed = 0.0f;
			next = 0;
			return true;
		}

		std::size_t End(float a_seconds, std::size_t a_count)
		{
			elapsed = std::min(1.0f, elapsed + std::max(0.0f, a_seconds));
			const auto due = static_cast<std::size_t>(std::ceil(elapsed * static_cast<float>(a_count)));
			return std::min({ a_count, due, next + 4 });
		}
	};

	struct Times
	{
		double total{}, worst{};
		unsigned count{};

		void Add(double a_us)
		{
			total += a_us;
			worst = std::max(worst, a_us);
			++count;
		}
		double Average() const { return count ? total / count : 0.0; }
	};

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
