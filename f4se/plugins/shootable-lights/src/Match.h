#pragma once

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <span>
#include <tuple>
#include <vector>

namespace lamps
{
	using Point = std::array<float, 3>;
	using ID = std::uint32_t;

	constexpr bool bullet(bool player, bool weapon, bool ammo, ID flags, bool explosive, float speed)
	{
		return player && weapon && ammo && (flags & 0x7F0002u) == 0x10000u && !explosive && speed >= 13000;
	}

	struct Fixture
	{
		ID id;
		Point origin, low, high;  // world AABB from all eight transformed corners
		bool ceiling;
	};

	struct Source
	{
		ID id;
		Point origin;
		bool spot;
	};

	struct Panel
	{
		ID id;
		Point center, half;
		std::array<Point, 3> axes;  // local unit axes in world space

		Point local(Point p) const
		{
			Point result{};
			for (int i = 0; i < 3; ++i)
				for (int j = 0; j < 3; ++j)
					result[i] += (p[j] - center[j]) * axes[i][j];
			return result;
		}

		// Geometric proxy only. Require opposite outer faces and a crossing
		// inside the finite rectangle at the panel's midplane.
		bool separates(Point start, Point end) const
		{
			const auto a = local(start);
			const auto b = local(end);
			const auto k = std::min_element(half.begin(), half.end()) - half.begin();
			if (!((a[k] > half[k] && b[k] < -half[k]) ||
			      (b[k] > half[k] && a[k] < -half[k])))
				return false;
			const float t = a[k] / (a[k] - b[k]);
			for (int i = 0; i < 3; ++i)
				if (std::abs(a[i] + t * (b[i] - a[i])) > half[i] + 0.0001f)
					return false;
			return true;
		}
	};

	struct Candidate
	{
		ID light, panel{}, sharedWith{};
		bool spot;
		float sideSquared, distanceSquared;
	};

	inline bool inColumn(const Fixture& f, const Source& s, Candidate& c)
	{
		c = { s.id, 0, 0, s.spot, 0, 0 };
		for (int i = 0; i < 3; ++i) {
			const float d = s.origin[i] - f.origin[i];
			c.distanceSquared += d * d;
			const float gap = s.origin[i] - std::clamp(s.origin[i], f.low[i], f.high[i]);
			if (i < 2)
				c.sideSquared += gap * gap;
			else if (gap > 64 || gap < (f.ceiling ? -200 : -64))
				return false;
		}
		return c.sideSquared <= 64 * 64 && c.distanceSquared <= 550 * 550;
	}

	// Caller supplies clean sources, structural panels and all possible
	// owners in this interior, including fixtures ineligible as targets.
	template <class Observe>
	std::vector<Candidate> match(const Fixture& hit, std::span<const Source> sources,
		std::span<const Fixture> owners, std::span<const Panel> panels, Observe observe)
	{
		std::vector<Candidate> result;
		if (!hit.ceiling)
			return result;
		for (const auto& s : sources) {
			Candidate c{};
			if (!inColumn(hit, s, c))
				continue;
			auto obstruction = [&](const Fixture& f) -> ID {
				for (const auto& p : panels)
					if (p.separates(f.origin, s.origin))
						return p.id;
				return 0;
			};
			c.panel = obstruction(hit);
			if (!c.panel) {
				for (const auto& f : owners) {
					Candidate other{};
					if (f.id != hit.id && inColumn(f, s, other) && !obstruction(f)) {
						c.sharedWith = f.id;
						break;
					}
				}
			}
			observe(hit.id, c);
			if (!c.panel && !c.sharedWith)
				result.push_back(c);
		}
		std::sort(result.begin(), result.end(), [](const Candidate& a, const Candidate& b) {
			return std::tuple{ !a.spot, a.sideSquared, a.distanceSquared, a.light } <
			       std::tuple{ !b.spot, b.sideSquared, b.distanceSquared, b.light };
		});
		if (result.size() > 3)
			result.resize(3);
		return result;
	}
}
