#pragma once

#include "Squad.h"

#include <fstream>
#include <limits>
#include <queue>
#include <sstream>
#include <string>
#include <unordered_map>

// The killhouse as the simulator sees it: walls, low cover, doorways, and ways through on a grid. Meters.
class Building final : public Squad::World
{
public:
	using Vec = Squad::Vec;
	using Field = std::vector<float>;

	struct Box
	{
		float x0, y0, x1, y1;
	};

	struct Door
	{
		Vec  at;
		bool alongX;  // the wall runs east
	};

	std::vector<Vec> spots;

	explicit Building(const std::string& a_path)
	{
		std::ifstream file(a_path);
		std::string   line, kind;
		while (std::getline(file, line)) {
			std::istringstream in(line);
			in >> kind;
			if (Box box{}; kind == "wall" && in >> box.x0 >> box.y0 >> box.x1 >> box.y1) {
				walls.push_back(box);
			} else if (kind == "cover" && in >> box.x0 >> box.y0 >> box.x1 >> box.y1) {
				cover.push_back(box);
			} else if (Door door{}; kind == "door" && in >> door.at.x >> door.at.y >> door.alongX) {
				doors.push_back(door);
			} else if (Vec spot; kind == "spot" && in >> spot.x >> spot.y) {
				spots.push_back(spot);
			} else if (kind == "size") {
				in >> size.x >> size.y;
			}
		}
		width = static_cast<int>(size.x / CELL);
		height = static_cast<int>(size.y / CELL);
		Rasterize();
		LabelRooms();
	}

	static float Distance(const Vec& a_a, const Vec& a_b) { return std::hypot(a_a.x - a_b.x, a_a.y - a_b.y); }

	bool Sees(const Vec& a_a, const Vec& a_b) const
	{
		return std::ranges::none_of(walls, [&](const Box& a_wall) {
			const Vec p{ a_wall.x0, a_wall.y0 }, q{ a_wall.x1, a_wall.y1 };
			return Side(a_a, a_b, p) * Side(a_a, a_b, q) < 0 && Side(p, q, a_a) * Side(p, q, a_b) < 0;
		});
	}

	int Room(const Vec& a_at) const { return rooms[Index(Nearest(a_at))]; }

	// Distances on foot to a place. Room a_closed can't be entered; -1 for none.
	const Field& To(const Vec& a_to, int a_closed) const
	{
		const auto goal = Index(Nearest(a_to));
		auto [it, isNew] = fields.try_emplace(static_cast<long long>(goal) * 64 + a_closed + 1);
		if (isNew) {
			it->second.assign(free.size(), FAR);
			using Entry = std::pair<float, int>;
			std::priority_queue<Entry, std::vector<Entry>, std::greater<>> open;
			it->second[goal] = 0.0f;
			open.push({ 0.0f, goal });
			while (!open.empty()) {
				const auto [cost, at] = open.top();
				open.pop();
				if (cost > it->second[at]) {
					continue;
				}
				ForNeighbors(at, [&](int a_next, float a_step) {
					if ((a_closed < 0 || rooms[a_next] != a_closed) && cost + a_step < it->second[a_next]) {
						it->second[a_next] = cost + a_step;
						open.push({ cost + a_step, a_next });
					}
				});
			}
		}
		return it->second;
	}

	float Walk(const Vec& a_from, const Vec& a_to, const Vec& a_around) const override
	{
		return To(a_to, Room(a_around))[Index(Nearest(a_from))];
	}

	// The next place on the way after a_meters.
	Vec Step(Vec a_from, const Vec& a_to, int a_closed, float a_meters) const
	{
		const auto& field = To(a_to, a_closed);
		if (Distance(a_from, a_to) <= a_meters) {
			return a_to;
		}
		// Look a little ahead, so that paths are not made of 45 degree turns.
		int cell = Index(Nearest(a_from));
		if (field[cell] >= FAR) {
			return a_from;
		}
		Vec ahead = a_to;
		for (int i = 0; i < 6; ++i) {
			int   best = cell;
			ForNeighbors(cell, [&](int a_next, float) { best = field[a_next] < field[best] ? a_next : best; });
			if (best == cell) {
				break;
			}
			if (!Clear(a_from, Center(best))) {
				break;
			}
			cell = best;
			ahead = Center(best);
		}
		const auto length = std::max(Distance(a_from, ahead), 0.01f);
		const auto part = std::min(1.0f, a_meters / length);
		return { a_from.x + (ahead.x - a_from.x) * part, a_from.y + (ahead.y - a_from.y) * part };
	}

	// The two sides of every doorway of the room, and where to stand outside. The plugin finds these in
	// the navmesh instead, see Floor.h there.
	std::vector<Squad::Doorway> DoorwaysTo(const Vec& a_place, float = 0.0f) const override
	{
		std::vector<Squad::Doorway> found;
		const int                   room = Room(a_place);
		for (const auto& door : doors) {
			for (const float side : { -1.0f, 1.0f }) {
				const auto Off = [&](float a_out, float a_along) {
					return door.alongX ? Vec{ door.at.x + a_along, door.at.y + side * a_out } : Vec{ door.at.x + side * a_out, door.at.y + a_along };
				};
				if (Room(Off(-0.8f, 0)) != room || Room(Off(0.8f, 0)) == room) {
					continue;
				}
				Squad::Doorway way{ Off(-1.2f, 0), { Off(0.8f, 1.5f), Off(0.8f, 2.4f) }, {}, {}, door.at, { Off(1, 0).x - door.at.x, Off(1, 0).y - door.at.y } };
				if (!IsFree(way.stacks[0]) || Sees(way.stacks[0], a_place)) {
					way.stacks = { Off(0.8f, -1.5f), Off(0.8f, -2.4f) };
				}
				way.goals = { way.inside, way.inside };
				way.posts = Posts(door.at, Off(0.8f, 0), a_place, room);
				found.push_back(way);
			}
		}
		return found;
	}

	Vec RandomPlace(std::mt19937& a_random, const Vec& a_near, float a_radius) const
	{
		const auto& field = To(a_near, -1);
		while (true) {
			// Every eighth cell each way, so that the ways to them can be kept.
			const int x = std::uniform_int_distribution{ 0, width / 8 - 1 }(a_random) * 8, y = std::uniform_int_distribution{ 0, height / 8 - 1 }(a_random) * 8;
			const auto cell = y * width + x;
			if (free[cell] && field[cell] < a_radius) {
				return Center(cell);
			}
		}
	}

private:
	static constexpr float CELL{ 0.3f };
	static constexpr float BODY{ 0.3f };
	static constexpr float FAR{ 1e6f };

	static float Side(const Vec& a_a, const Vec& a_b, const Vec& a_c)
	{
		return (a_b.x - a_a.x) * (a_c.y - a_a.y) - (a_b.y - a_a.y) * (a_c.x - a_a.x);
	}

	int Index(std::pair<int, int> a_cell) const { return a_cell.second * width + a_cell.first; }
	Vec Center(int a_cell) const { return { (a_cell % width + 0.5f) * CELL, (a_cell / width + 0.5f) * CELL }; }

	std::pair<int, int> Nearest(const Vec& a_at) const
	{
		const int x = std::clamp(static_cast<int>(a_at.x / CELL), 0, width - 1), y = std::clamp(static_cast<int>(a_at.y / CELL), 0, height - 1);
		for (int r = 0; r < 8; ++r) {
			std::pair<int, int> best{ -1, -1 };
			float               shortest = FAR;
			for (int j = std::max(0, y - r); j <= std::min(height - 1, y + r); ++j) {
				for (int i = std::max(0, x - r); i <= std::min(width - 1, x + r); ++i) {
					const auto d = Distance(a_at, Center(j * width + i));
					if (free[j * width + i] && d < shortest) {
						shortest = d;
						best = { i, j };
					}
				}
			}
			if (best.first >= 0) {
				return best;
			}
		}
		return { x, y };
	}

	bool IsFree(const Vec& a_at) const
	{
		const int x = static_cast<int>(a_at.x / CELL), y = static_cast<int>(a_at.y / CELL);
		return x >= 0 && y >= 0 && x < width && y < height && free[y * width + x];
	}

	bool Clear(const Vec& a_from, const Vec& a_to) const
	{
		const int steps = static_cast<int>(Distance(a_from, a_to) / (CELL / 2)) + 1;
		for (int i = 1; i <= steps; ++i) {
			const float f = static_cast<float>(i) / static_cast<float>(steps);
			if (!IsFree({ a_from.x + (a_to.x - a_from.x) * f, a_from.y + (a_to.y - a_from.y) * f })) {
				return false;
			}
		}
		return true;
	}

	template <class F>
	void ForNeighbors(int a_cell, F a_use) const
	{
		const int x = a_cell % width, y = a_cell / width;
		for (int dy = -1; dy <= 1; ++dy) {
			for (int dx = -1; dx <= 1; ++dx) {
				const int i = x + dx, j = y + dy;
				if ((dx || dy) && i >= 0 && j >= 0 && i < width && j < height && free[j * width + i] && free[y * width + i] && free[j * width + x]) {
					a_use(j * width + i, CELL * (dx && dy ? 1.4142f : 1.0f));
				}
			}
		}
	}

	void Rasterize()
	{
		free.assign(static_cast<std::size_t>(width) * height, true);
		const auto Block = [&](const Box& a_box) {
			for (int cell = 0; cell < width * height; ++cell) {
				const auto at = Center(cell);
				const auto dx = std::max({ a_box.x0 - at.x, at.x - a_box.x1, 0.0f }), dy = std::max({ a_box.y0 - at.y, at.y - a_box.y1, 0.0f });
				if (std::hypot(dx, dy) < BODY) {
					free[cell] = false;
				}
			}
		};
		std::ranges::for_each(walls, Block);
		std::ranges::for_each(cover, Block);
	}

	void LabelRooms()
	{
		rooms.assign(free.size(), -1);
		const auto Doorway = [&](int a_cell) {
			const auto at = Center(a_cell);
			return std::ranges::any_of(doors, [&](const Door& a_door) {
				const auto across = a_door.alongX ? at.y - a_door.at.y : at.x - a_door.at.x, along = a_door.alongX ? at.x - a_door.at.x : at.y - a_door.at.y;
				return std::abs(across) < CELL && std::abs(along) < 1.6f;
			});
		};
		int next = 0;
		for (int first = 0; first < width * height; ++first) {
			if (!free[first] || rooms[first] >= 0 || Doorway(first)) {
				continue;
			}
			std::vector<int> open{ first };
			rooms[first] = next;
			while (!open.empty()) {
				const int at = open.back();
				open.pop_back();
				ForNeighbors(at, [&](int a_next, float) {
					if (rooms[a_next] < 0 && !Doorway(a_next)) {
						rooms[a_next] = next;
						open.push_back(a_next);
					}
				});
			}
			++next;
		}
	}

	// Near cover, 3 to 8 m from the doorway, in view of it and out of the player's.
	std::array<Vec, 2> Posts(const Vec& a_door, const Vec& a_front, const Vec& a_target, int a_room) const
	{
		const auto&        field = To(a_front, a_room);
		std::array<Vec, 2> posts{ a_front, a_front };
		for (std::size_t n = 0; n < posts.size(); ++n) {
			float best = -FAR;
			for (int cell = 0; cell < width * height; ++cell) {
				if (!free[cell] || field[cell] < 2.5f || field[cell] > 8.0f) {
					continue;
				}
				const auto at = Center(cell);
				if (!Sees(at, a_door) || (n == 1 && Distance(at, posts[0]) < 2.0f)) {
					continue;
				}
				float nearest = 4.0f;
				for (const auto& box : cover) {
					nearest = std::min(nearest, Distance(at, { (box.x0 + box.x1) / 2, (box.y0 + box.y1) / 2 }));
				}
				const float score = -nearest - 0.3f * field[cell] - (Sees(at, a_target) ? 5.0f : 0.0f);
				if (score > best) {
					best = score;
					posts[n] = at;
				}
			}
		}
		return posts;
	}

	std::vector<Box>                             walls, cover;
	std::vector<Door>                            doors;
	Vec                                          size;
	int                                          width{ 0 }, height{ 0 };
	std::vector<char>                            free;
	std::vector<int>                             rooms;
	mutable std::unordered_map<long long, Field> fields;
};
