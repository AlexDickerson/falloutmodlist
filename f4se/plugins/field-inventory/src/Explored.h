#pragma once

// Which parts of a building the player has been to. While the game runs, only the player's trail is kept: a spot every
// step or two. What the trail reveals is worked out when the map opens and the game is paused, because the game can
// change the navmesh at any time while it runs.
// The game has a record of its own for its local map, but that one reaches 14 meters through walls and to all floors.

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <functional>
#include <limits>
#include <map>
#include <queue>
#include <utility>
#include <vector>

namespace Explored
{
	using Point = std::array<float, 3>;

	constexpr float STEP = 100.0F;   // how far apart the spots of a trail are
	constexpr float REACH = 800.0F;  // how far you see from the trail, in steps on the floor: 11 meters
	constexpr float NEAR = 200.0F;   // how far off the floor a spot may be, on a table for example

	// In units of 4, so that it fits every building.
	using Spot = std::array<std::int16_t, 3>;
	using Trail = std::vector<Spot>;

	inline Spot Pack(const Point& a_point)
	{
		Spot spot{};
		for (std::size_t i = 0; i < 3; ++i) {
			spot[i] = static_cast<std::int16_t>(std::clamp(std::round(a_point[i] / 4), -32767.0F, 32767.0F));
		}
		return spot;
	}

	inline Point Unpack(const Spot& a_spot)
	{
		return { a_spot[0] * 4.0F, a_spot[1] * 4.0F, a_spot[2] * 4.0F };
	}

	inline float Distance(const Point& a_left, const Point& a_right)
	{
		return std::hypot(a_left[0] - a_right[0], a_left[1] - a_right[1], a_left[2] - a_right[2]);
	}

	// False if the trail already passes here.
	inline bool Walk(Trail& a_trail, const Point& a_here)
	{
		if (std::ranges::any_of(a_trail, [&](const Spot& a_spot) { return Distance(Unpack(a_spot), a_here) < STEP; })) {
			return false;
		}
		a_trail.push_back(Pack(a_here));
		return true;
	}

	struct Face
	{
		std::array<Point, 3> corners{};
		std::array<int, 3>   next{ -1, -1, -1 };  // the face behind each edge
		bool                 shut{ false };       // a closed door stands on it
	};

	// To the closest spot of the face. The height counts at that spot.
	inline float Distance(const Face& a_face, const Point& a_from)
	{
		const auto& [a, b, c] = a_face.corners;
		const auto side = [&](const Point& p, const Point& q) { return (q[0] - p[0]) * (a_from[1] - p[1]) - (q[1] - p[1]) * (a_from[0] - p[0]); };
		const auto ab = side(a, b), bc = side(b, c), ca = side(c, a), all = ab + bc + ca;
		if (std::abs(all) > 0.01F && ((ab >= 0 && bc >= 0 && ca >= 0) || (ab <= 0 && bc <= 0 && ca <= 0))) {
			return std::abs((a[2] * bc + b[2] * ca + c[2] * ab) / all - a_from[2]);
		}
		auto best = std::numeric_limits<float>::max();
		for (std::size_t i = 0; i < 3; ++i) {
			const auto& p = a_face.corners[i];
			const auto& q = a_face.corners[(i + 1) % 3];
			const auto  dx = q[0] - p[0], dy = q[1] - p[1], length = dx * dx + dy * dy;
			const auto  t = length > 0 ? std::clamp(((a_from[0] - p[0]) * dx + (a_from[1] - p[1]) * dy) / length, 0.0F, 1.0F) : 0.0F;
			best = std::min(best, Distance(Point{ p[0] + dx * t, p[1] + dy * t, p[2] + (q[2] - p[2]) * t }, a_from));
		}
		return best;
	}

	// The face closest to the spot, or -1 if none is within the limit.
	inline int Closest(const std::vector<Face>& a_faces, const Point& a_from, float a_limit)
	{
		int  found = -1;
		auto best = a_limit;
		for (std::size_t i = 0; i < a_faces.size(); ++i) {
			// Most faces are far away, and this is quicker than measuring them.
			const auto& c = a_faces[i].corners;
			if (std::min({ c[0][0], c[1][0], c[2][0] }) - best > a_from[0] || std::max({ c[0][0], c[1][0], c[2][0] }) + best < a_from[0] ||
				std::min({ c[0][1], c[1][1], c[2][1] }) - best > a_from[1] || std::max({ c[0][1], c[1][1], c[2][1] }) + best < a_from[1]) {
				continue;
			}
			if (const auto far = Distance(a_faces[i], a_from); far < best) {
				best = far;
				found = static_cast<int>(i);
			}
		}
		return found;
	}

	// Which faces are within reach of the trail, walking and without opening a door.
	inline std::vector<bool> Seen(const std::vector<Face>& a_faces, const Trail& a_trail)
	{
		struct Stop
		{
			float far;
			int   face;
			Point at;
			bool  start;

			bool operator>(const Stop& a_other) const { return far > a_other.far; }
		};
		std::priority_queue<Stop, std::vector<Stop>, std::greater<>> open;
		for (const auto& spot : a_trail) {
			const auto at = Unpack(spot);
			if (const auto face = Closest(a_faces, at, NEAR); face >= 0) {
				open.push({ 0, face, at, true });
			}
		}

		std::vector<bool>  seen(a_faces.size());
		std::vector<float> best(a_faces.size(), std::numeric_limits<float>::max());
		while (!open.empty()) {
			const auto stop = open.top();
			open.pop();
			// Several spots can start on one large face, and each of them counts.
			if (!stop.start && stop.far > best[stop.face]) {
				continue;
			}
			best[stop.face] = std::min(best[stop.face], stop.far);
			seen[stop.face] = true;
			const auto& face = a_faces[stop.face];
			if (face.shut && !stop.start) {
				continue;
			}
			for (std::size_t i = 0; i < 3; ++i) {
				const auto next = face.next[i];
				if (next < 0 || static_cast<std::size_t>(next) >= a_faces.size()) {
					continue;
				}
				const auto& p = face.corners[i];
				const auto& q = face.corners[(i + 1) % 3];
				const Point middle{ (p[0] + q[0]) / 2, (p[1] + q[1]) / 2, (p[2] + q[2]) / 2 };
				if (const auto far = stop.far + Distance(stop.at, middle); far <= REACH && far < best[next]) {
					best[next] = far;
					open.push({ far, next, middle, false });
				}
			}
		}
		return seen;
	}

	// By the form ID of the building's cell.
	using Trails = std::map<std::uint32_t, Trail>;
}
