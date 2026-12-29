#pragma once

// Where the player looks, where a marker shows on screen, and which objects are around a point. No game code.

#include <algorithm>
#include <array>
#include <cmath>
#include <optional>

namespace Geometry
{
	struct Vec
	{
		float x{ 0.0f }, y{ 0.0f }, z{ 0.0f };

		Vec   operator+(const Vec& a_o) const { return { x + a_o.x, y + a_o.y, z + a_o.z }; }
		Vec   operator-(const Vec& a_o) const { return { x - a_o.x, y - a_o.y, z - a_o.z }; }
		Vec   operator*(float a_f) const { return { x * a_f, y * a_f, z * a_f }; }
		float Dot(const Vec& a_o) const { return x * a_o.x + y * a_o.y + z * a_o.z; }
		Vec   Cross(const Vec& a_o) const { return { y * a_o.z - z * a_o.y, z * a_o.x - x * a_o.z, x * a_o.y - y * a_o.x }; }
		float Length() const { return std::sqrt(Dot(*this)); }
	};

	// On screen, from 0 to 1 from the left and from the top.
	struct Spot
	{
		float x{ 0.0f }, y{ 0.0f };
	};

	// The camera's world to screen matrix: rows for left to right, bottom to top, depth, and distance along the view.
	class View
	{
	public:
		using Matrix = std::array<std::array<float, 4>, 4>;

		explicit View(const Matrix& a_matrix) :
			m(a_matrix) {}

		// The direction of the middle of the screen. Empty if the matrix is not a camera's.
		std::optional<Vec> Forward() const
		{
			auto       out = Row(0).Cross(Row(1));
			const auto length = out.Length();
			if (!std::isfinite(length) || length < 1e-12f) {
				return std::nullopt;
			}
			out = out * (1.0f / length);
			const auto along = out.Dot(Row(3));
			if (std::abs(along) < 1e-6f) {
				return std::nullopt;
			}
			return along > 0.0f ? out : out * -1.0f;
		}

		// Empty for a point behind the camera. Points beside the screen come out below 0 or above 1.
		std::optional<Spot> Project(const Vec& a_point) const
		{
			const auto clip = Clip(a_point);
			return clip.w < NEAR_BY ? std::nullopt : std::optional{ OnScreen(clip) };
		}

		// The part of a line that is in front of the camera.
		std::optional<std::array<Spot, 2>> Project(const Vec& a_from, const Vec& a_to) const
		{
			auto a = Clip(a_from), b = Clip(a_to);
			if (a.w < NEAR_BY && b.w < NEAR_BY) {
				return std::nullopt;
			}
			const auto cut = [](const Point& a_behind, const Point& a_front) {
				const auto t = (NEAR_BY - a_behind.w) / (a_front.w - a_behind.w);
				return Point{ std::lerp(a_behind.x, a_front.x, t), std::lerp(a_behind.y, a_front.y, t), NEAR_BY };
			};
			if (a.w < NEAR_BY) {
				a = cut(a, b);
			} else if (b.w < NEAR_BY) {
				b = cut(b, a);
			}
			return std::array{ OnScreen(a), OnScreen(b) };
		}

	private:
		struct Point
		{
			float x, y, w;
		};

		static constexpr float NEAR_BY{ 1.0f };

		Vec         Row(std::size_t a_row) const { return { m[a_row][0], m[a_row][1], m[a_row][2] }; }
		Point       Clip(const Vec& a_p) const { return { Row(0).Dot(a_p) + m[0][3], Row(1).Dot(a_p) + m[1][3], Row(3).Dot(a_p) + m[3][3] }; }
		static Spot OnScreen(const Point& a_p) { return { 0.5f + 0.5f * a_p.x / a_p.w, 0.5f - 0.5f * a_p.y / a_p.w }; }

		Matrix m;
	};

	// An object's box, placed in the world.
	struct Box
	{
		Vec   least, most;  // in the object's own directions, before scaling
		Vec   place;
		Vec   angles;  // radians, as the game stores them: clockwise, turned around z first, then y, then x
		float scale{ 1.0f };

		bool Holds(const Vec& a_point, float a_margin) const
		{
			// Back through the turns in the opposite order.
			auto p = a_point - place;
			p = { p.x, p.y * std::cos(angles.x) - p.z * std::sin(angles.x), p.y * std::sin(angles.x) + p.z * std::cos(angles.x) };
			p = { p.x * std::cos(angles.y) + p.z * std::sin(angles.y), p.y, -p.x * std::sin(angles.y) + p.z * std::cos(angles.y) };
			p = { p.x * std::cos(angles.z) - p.y * std::sin(angles.z), p.x * std::sin(angles.z) + p.y * std::cos(angles.z), p.z };
			const auto inside = [&](float a_at, float a_least, float a_most) {
				return a_at >= a_least * scale - a_margin && a_at <= a_most * scale + a_margin;
			};
			return inside(p.x, least.x, most.x) && inside(p.y, least.y, most.y) && inside(p.z, least.z, most.z);
		}

		float Volume() const
		{
			const auto size = (most - least) * scale;
			return size.x * size.y * size.z;
		}
	};
}
