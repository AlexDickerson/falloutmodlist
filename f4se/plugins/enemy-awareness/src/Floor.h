#pragma once

#include "Flank.h"
#include "Retreat.h"
#include "Squad.h"
#include "Sweep.h"

#include <functional>
#include <queue>
#include <string>
#include <utility>

// The floor around a place, read from navmesh triangles: rooms, their doorways, and where to stand outside them. No
// game code, so it is tested on real navmeshes without the game. Meters. Only what can be reached from the place on
// foot counts, and where floors lie above each other, only the nearest one.
class Floor final : public Squad::World
{
public:
	using Vec = Squad::Vec;

	struct Vertex
	{
		float x, y, z;
	};
	using Triangle = std::array<Vertex, 3>;

	static constexpr float RADIUS{ 45.0f };  // how far around the place it looks

	Floor(const std::vector<Triangle>& a_triangles, const Vertex& a_place)
	{
		origin = { a_place.x - RADIUS, a_place.y - RADIUS };
		Rasterize(a_triangles, a_place);
		start = Nearest({ a_place.x, a_place.y }, 2.0f);
		if (start >= 0) {
			KeepReachable();
			MeasureClearance();
			LabelRooms();
		}
	}

	bool  IsValid() const { return start >= 0; }
	float Height(const Vec& a_at) const { return HeightAt(a_at); }

	struct Room
	{
		int   id{ -1 };
		float area{ 0.0f };  // square meters
		Vec   center;        // the walkable place nearest its middle
		float radius{ 0.0f };
		bool  cut{ false };  // goes on past the edge of what was looked at
	};

	// Small enough to hole up in, and all of it known.
	static bool IsClosed(const Room& a_room) { return a_room.id >= 0 && a_room.area <= MAX_CLOSED && !a_room.cut; }

	// Too big to hole up in, but still one room.
	static bool IsHall(const Room& a_room) { return a_room.id >= 0 && a_room.area > MAX_CLOSED && a_room.area <= MAX_HALL && !a_room.cut; }

	Room RoomAt(const Vec& a_place) const
	{
		const int cell = Nearest(a_place, 2.0f);
		return cell < 0 ? Room{} : rooms[label[cell]];
	}

	// The nearest other place in the same room, away from all of the ones that were tried. The last of them if there is none.
	Vec Another(const std::vector<Vec>& a_tried) const
	{
		constexpr float APART{ 1.5f };  // meters. What blocks one place often blocks the one beside it

		const auto& last = a_tried.back();
		const int   room = RoomAt(a_tried.front()).id;
		const int   cell = NearestIf(a_tried.front(), [&](int a_cell) {
			return label[a_cell] == room && std::ranges::all_of(a_tried, [&](const Vec& a_at) { return Distance(a_at, Center(a_cell)) >= APART; });
		});
		return room < 0 || cell < 0 ? last : Center(cell);
	}

	// The nearest place in the same room with space to every side, for someone wedged between furniture and a wall. Empty
	// if they have space already, or if there is none close by.
	std::optional<Vec> OutOfTightSpot(const Vec& a_at) const
	{
		const int at = Nearest(a_at, 1.0f);
		if (at < 0 || clearance[at] >= SPACE) {
			return std::nullopt;
		}
		const int cell = NearestIf(a_at, [&](int a_cell) { return label[a_cell] == label[at] && clearance[a_cell] >= SPACE; });
		return cell < 0 ? std::nullopt : std::optional{ Center(cell) };
	}

	// The way to a place without setting foot in room a_closed, as stops. Just the place if the shortest way does that.
	// Takes a few milliseconds and keeps nothing, so it can run beside the game.
	std::vector<Vec> WayAround(const Vec& a_from, const Vec& a_to, int a_closed) const
	{
		const int from = Nearest(a_from, 2.0f), to = Nearest(a_to, 2.0f);
		if (from < 0 || to < 0 || a_closed < 0 || label[from] == a_closed || label[to] == a_closed) {
			return { a_to };
		}
		const auto around = Distances(to, a_closed);
		if (around[from] >= FAR || Distances(to, -1)[from] >= around[from] - CELL) {
			return { a_to };
		}
		auto stops = Stops(Descend(around, from));
		stops.back() = a_to;
		return stops;
	}

	// The room the player most likely went into: the nearest closed one on foot from where they were last seen, not
	// behind the way they were going, and not one a friend is in. a_heading may be zero. Nothing if they were last seen
	// in a hall, or if the next room is far off and not where they were heading: then all rooms get checked instead.
	std::optional<Room> GuessRoom(const Vec& a_last, const Vec& a_heading, const std::vector<Vec>& a_friends) const
	{
		constexpr float MAX_WALK{ 25.0f };
		constexpr float CLOSE_BY{ 12.0f };   // any farther, and it has to lie the way they were going
		constexpr float AHEAD{ 0.7f };   // cosine: within 45 degrees of their way
		constexpr float ASIDE{ -0.5f };  // cosine: more than 120 degrees off their way

		if (const auto here = RoomAt(a_last); IsClosed(here)) {
			return here;
		} else if (IsHall(here)) {
			return std::nullopt;
		}
		std::vector<bool> taken(rooms.size(), false);
		for (const auto& at : a_friends) {
			if (const auto room = RoomAt(at); room.id >= 0) {
				taken[room.id] = true;
			}
		}
		const int from = Nearest(a_last, 2.0f);
		if (from < 0) {
			return std::nullopt;
		}
		// Each room by where one would enter it first.
		const auto         walk = Distances(from, -1);
		std::vector<int>   entry(rooms.size(), -1);
		std::vector<float> shortest(rooms.size(), MAX_WALK);
		for (int cell = 0; cell < SIZE * SIZE; ++cell) {
			if (const int room = label[cell]; room >= 0 && walk[cell] < shortest[room]) {
				shortest[room] = walk[cell];
				entry[room] = cell;
			}
		}
		const float speed = std::hypot(a_heading.x, a_heading.y);
		int         best = -1;
		for (int room = 0; room < static_cast<int>(rooms.size()); ++room) {
			if (entry[room] < 0 || taken[room] || !IsClosed(rooms[room]) || (best >= 0 && shortest[room] >= shortest[best])) {
				continue;
			}
			const auto  at = Center(entry[room]);
			const Vec   to{ at.x - a_last.x, at.y - a_last.y };
			const float length = std::hypot(to.x, to.y);
			const bool  moving = speed > 0.3f && length > 1.0f;
			const float along = moving ? (to.x * a_heading.x + to.y * a_heading.y) / (speed * length) : 0.0f;
			if (shortest[room] <= CLOSE_BY ? along >= ASIDE : along >= AHEAD) {
				best = room;
			}
		}
		return best < 0 ? std::nullopt : std::optional{ rooms[best] };
	}

	std::vector<Squad::Doorway> DoorwaysTo(const Vec& a_place) const override
	{
		std::vector<Squad::Doorway> found;
		const int                   room = RoomAt(a_place).id;
		if (room < 0) {
			return found;
		}
		// Where the room touches the rest: cells of the room next to cells of another, in one group per doorway.
		std::vector<char> edge(label.size(), 0);
		for (int cell = 0; cell < SIZE * SIZE; ++cell) {
			if (label[cell] == room) {
				ForNeighbors(cell, [&](int a_next, float) { edge[cell] |= label[a_next] != room; });
			}
		}
		for (int first = 0; first < SIZE * SIZE; ++first) {
			if (!edge[first]) {
				continue;
			}
			std::vector<int> group{ first };
			edge[first] = 0;
			for (std::size_t i = 0; i < group.size(); ++i) {
				ForAround(group[i], 2, [&](int a_next) {
					if (edge[a_next]) {
						edge[a_next] = 0;
						group.push_back(a_next);
					}
				});
			}
			if (const auto doorway = MakeDoorway(group, room, a_place)) {
				found.push_back(*doorway);
			}
		}
		return found;
	}

	void PlaceGoals(Squad::Doorway& a_way, const Vec& a_target) const override
	{
		const int room = RoomAt(a_way.inside).id;
		// Two different places well past the doorway, so that nobody stops in it and the second has room to follow.
		// Not close to the player: in the game, half of the walks to a place within 2.5 m of them found no way, against 1 in
		// 40 to places farther off. Why is not known.
		constexpr float OFF_TARGET{ 3.0f }, PAST_DOORWAY{ 2.0f }, APART{ 0.7f };  // meters
		for (std::size_t i = 0; i < a_way.goals.size(); ++i) {
			const float aside = i == 0 ? -0.7f : 0.7f;
			const Vec   goal{ a_way.middle.x - a_way.out.x * 3.2f - a_way.out.y * aside, a_way.middle.y - a_way.out.y * 3.2f + a_way.out.x * aside };
			int         cell = -1;
			// Closer to the player only if the room has nothing else.
			for (float off = OFF_TARGET; cell < 0 && off >= 1.0f; off -= 0.5f) {
				cell = NearestIf(goal, [&](int a_cell) {
					const auto at = Center(a_cell);
					return label[a_cell] == room && Distance(at, a_target) >= off && Distance(at, a_way.middle) >= PAST_DOORWAY &&
					       (i == 0 || Distance(at, a_way.goals[0]) >= APART);
				});
			}
			if (cell < 0) {
				cell = NearestIf(goal, [&](int a_cell) { return label[a_cell] == room; });
			}
			a_way.goals[i] = cell < 0 ? a_way.inside : Center(cell);
		}
		// Each goes to the side across from where they wait. In the game, 4 of 67 of those found no way. When both kept to
		// their own side, 17 of 78 didn't, always the same one of the two. Why is not known.
		const auto Side = [&](const Vec& a_at) { return (a_at.x - a_way.middle.x) * a_way.out.y - (a_at.y - a_way.middle.y) * a_way.out.x; };
		if (Side(a_way.stacks[0]) * Side(a_way.goals[0]) > 0.0f) {
			std::swap(a_way.goals[0], a_way.goals[1]);
		}
	}

	float Walk(const Vec& a_from, const Vec& a_to, const Vec& a_around) const override
	{
		const int from = Nearest(a_from, 2.0f), to = Nearest(a_to, 2.0f);
		if (from < 0 || to < 0) {
			return FAR;
		}
		const int room = RoomAt(a_around).id;
		auto [it, isNew] = walks.try_emplace({ to, room });
		if (isNew) {
			it->second = Distances(to, room);
		}
		return it->second[from];
	}

	bool IsTogether(const Vec& a_a, const Vec& a_b) const override
	{
		const int room = RoomAt(a_a).id;
		return room >= 0 && room == RoomAt(a_b).id;
	}

	// How far every place is from a_to on foot, for the next two. Empty if a_to is off the floor. Takes some milliseconds.
	std::vector<float> WalksTo(const Vec& a_to) const
	{
		const int to = Nearest(a_to, 2.0f);
		return to < 0 ? std::vector<float>{} : Distances(to, -1);
	}

	float WalkFrom(const std::vector<float>& a_walks, const Vec& a_from) const
	{
		const int from = Nearest(a_from, 2.0f);
		return from < 0 || a_walks.empty() ? FAR : a_walks[from];
	}

	// On the way from a_from, a_left meters before its end. Beside furniture or a wall if there is any near, to have cover.
	Vec StopOnWay(const std::vector<float>& a_walks, const Vec& a_from, float a_left) const
	{
		constexpr float ASIDE{ 2.0f }, TIGHT{ 0.35f }, BESIDE{ 0.9f };  // meters

		const int from = Nearest(a_from, 2.0f);
		if (from < 0 || a_walks.empty() || a_walks[from] >= FAR) {
			return a_from;
		}
		const auto path = Descend(a_walks, from);
		const auto it = std::ranges::find_if(path, [&](int a_cell) { return a_walks[a_cell] <= a_left; });
		const auto on = Center(it == path.end() ? path.back() : *it);
		const int  cell = NearestIf(on, [&](int a_cell) {
			return clearance[a_cell] >= TIGHT && clearance[a_cell] <= BESIDE && std::abs(a_walks[a_cell] - a_left) < ASIDE;
		});
		return cell < 0 || a_left <= 0.0f ? on : Center(cell);
	}

	static constexpr float SPACE{ 0.5f };  // meters to every side. With less, an enemy can get stuck

	static constexpr Vec NOWHERE{ -1.0e6f, -1.0e6f };

	// The small rooms around the place where the player was lost, nearest first, and where to look at each of them from.
	// Without the room around a_done, which they just searched.
	std::vector<SweepRoom> PlanSweep(const Vec& a_lost, const std::optional<Vec>& a_done = std::nullopt) const
	{
		constexpr float MOST_WALK{ 60.0f };
		constexpr std::size_t MOST_ROOMS{ 8 };
		constexpr float LOOK{ 7.0f };     // meters that one look covers
		constexpr float ENOUGH{ 0.85f };  // of the room
		constexpr std::size_t MOST_LOOKS{ 4 };

		std::vector<SweepRoom> found;
		const int              from = Nearest(a_lost, 2.0f);
		if (from < 0) {
			return found;
		}
		const auto walk = Distances(from, -1);
		const int  done = a_done ? RoomAt(*a_done).id : -1;
		const int  here = IsHall(RoomAt(a_lost)) ? RoomAt(a_lost).id : -1;  // the only hall they check
		std::vector<float>            distance(rooms.size(), FAR);
		std::vector<std::vector<int>> cells(rooms.size());
		for (int cell = 0; cell < SIZE * SIZE; ++cell) {
			if (const int room = label[cell]; room >= 0 && room != done && (room == here || IsClosed(rooms[room]))) {
				cells[room].push_back(cell);
				distance[room] = std::min(distance[room], walk[cell]);
			}
		}
		std::vector<int> nearest;
		for (int room = 0; room < static_cast<int>(rooms.size()); ++room) {
			if (distance[room] <= MOST_WALK) {
				nearest.push_back(room);
			}
		}
		// The rest is slow, so only for the ones they will get to.
		std::ranges::sort(nearest, {}, [&](int a_room) { return distance[a_room]; });
		nearest.resize(std::min(nearest.size(), MOST_ROOMS));
		for (const int id : nearest) {
			const auto& room = rooms[id];
			auto&       hidden = cells[id];
			SweepRoom   sweep;
			sweep.walk = distance[id];
			for (const auto& doorway : DoorwaysTo(room.center)) {
				sweep.doorways.push_back(doorway.stacks[0]);
				sweep.middles.push_back(doorway.middle);
				Walk(doorway.stacks[0], doorway.stacks[0], NOWHERE);  // takes a while the first time, so not in the game's thread
			}
			if (sweep.doorways.empty()) {
				continue;
			}
			// The middle first, and then the middle of whatever can't be seen from the places so far.
			const auto all = static_cast<float>(hidden.size());
			auto       at = room.center;
			while (true) {
				sweep.looks.push_back(at);
				std::erase_if(hidden, [&](int a_cell) { return Distance(at, Center(a_cell)) < LOOK && Clear(at, Center(a_cell)); });
				if (static_cast<float>(hidden.size()) <= (1.0f - ENOUGH) * all || sweep.looks.size() >= MOST_LOOKS) {
					break;
				}
				Vec middle;
				for (const int cell : hidden) {
					middle.x += Center(cell).x / static_cast<float>(hidden.size());
					middle.y += Center(cell).y / static_cast<float>(hidden.size());
				}
				at = Center(*std::ranges::min_element(hidden, {}, [&](int a_cell) { return Distance(Center(a_cell), middle); }));
			}
			found.push_back(std::move(sweep));
		}
		return found.empty() ? OpenPlaces(from, walk) : found;
	}

	// With no rooms around, the places near a_from that can't be seen from there, each like a room of its own.
	std::vector<SweepRoom> OpenPlaces(int a_from, const std::vector<float>& a_walk) const
	{
		constexpr float       MOST_WALK{ 25.0f }, LOOK{ 7.0f };
		constexpr std::size_t MOST_PLACES{ 6 };

		std::vector<SweepRoom> found;
		std::vector<int>       hidden;
		const auto             Forget = [&](const Vec& a_at) {
			std::erase_if(hidden, [&](int a_cell) { return Distance(a_at, Center(a_cell)) < LOOK && Clear(a_at, Center(a_cell)); });
		};
		for (int cell = 0; cell < SIZE * SIZE; ++cell) {
			if (a_walk[cell] <= MOST_WALK) {
				hidden.push_back(cell);
			}
		}
		Forget(Center(a_from));
		while (!hidden.empty() && found.size() < MOST_PLACES) {
			const int at = *std::ranges::min_element(hidden, {}, [&](int a_cell) { return a_walk[a_cell]; });
			// A little further on, so that one look covers more.
			const int  far = *std::ranges::max_element(hidden, {}, [&](int a_cell) {
				const float away = Distance(Center(a_cell), Center(at));
				return away < LOOK / 2 && Clear(Center(at), Center(a_cell)) ? away : -1.0f;
			});
			SweepRoom place;
			place.walk = a_walk[far];
			place.doorways = place.looks = { Center(far) };
			Forget(Center(far));
			std::erase(hidden, at);
			found.push_back(std::move(place));
		}
		return found;
	}

	// Who keeps the place under fire, and who goes around to it, out of its sight and from another side. Empty if nobody
	// can. Takes some milliseconds.
	// a_witness: the one who just saw the player there, and so can keep firing from where it stands.
	std::optional<FlankPlan> PlanFlank(const Vec& a_target, const std::vector<Squad::Soldier>& a_soldiers, std::optional<int> a_witness = std::nullopt) const
	{
		constexpr float SIGHT{ 40.0f }, PIN_LEAST{ 4.0f }, PIN_MOST{ 40.0f };
		constexpr float OPEN_COST{ 2.5f };       // a step in sight of the place counts as this many
		constexpr float LANE{ 3.0f }, LANE_COST{ 10.0f };  // and one near the pinner's line of fire
		constexpr float MOST_WALK{ 45.0f }, MOST_LANE{ 5.0f };
		constexpr float OTHER_SIDE{ 0.77f };     // cosine of 40 degrees between the pinner and the way in
		constexpr float LEAST_EDGE{ 4.0f };

		const int to = Nearest(a_target, 2.0f);
		if (to < 0 || a_soldiers.size() < 3) {
			return std::nullopt;
		}
		const auto       target = Center(to);
		std::vector<char> open(SIZE * SIZE, 0);
		std::vector<int>  views;
		for (int cell = 0; cell < SIZE * SIZE; ++cell) {
			const auto far = Distance(Center(cell), target);
			open[cell] = walkable[cell] && far <= SIGHT && Clear(Center(cell), target);
			if (open[cell] && far >= PIN_LEAST && far <= PIN_MOST) {
				views.push_back(cell);
			}
		}

		FlankPlan  plan;
		const auto toView = Spread(views, [](int) { return true; });
		float      shortest = MOST_WALK;
		int        pin = -1;
		for (const auto& soldier : a_soldiers) {
			const int   at = Nearest(soldier.at, 2.0f);
			const float cost = at < 0 ? FAR : toView[at] + 0.1f * Distance(soldier.at, target);
			const bool  witness = at >= 0 && soldier.id == a_witness && Distance(soldier.at, target) >= PIN_LEAST;
			if (witness) {
				plan.pinner = soldier.id;
				pin = at;
				break;
			}
			if (cost < shortest) {
				shortest = cost;
				plan.pinner = soldier.id;
				pin = Descend(toView, at).back();
			}
		}
		if (pin < 0) {
			return std::nullopt;
		}
		plan.target = target;
		plan.pin = Center(pin);

		const Vec   line{ plan.pin.x - target.x, plan.pin.y - target.y };
		const float length = std::hypot(line.x, line.y);
		const auto  InLane = [&](const Vec& a_at) {
			const float along = ((a_at.x - target.x) * line.x + (a_at.y - target.y) * line.y) / length;
			const float aside = std::abs((a_at.x - target.x) * line.y - (a_at.y - target.y) * line.x) / length;
			return along > 0.0f && along < length + LANE && aside < LANE && Distance(a_at, target) > LANE;
		};
		const auto around = Spread({ to }, [](int) { return true; }, [&](int a_next) {
			return InLane(Center(a_next)) ? LANE_COST : open[a_next] ? OPEN_COST : 1.0f;
		});
		std::vector<std::pair<float, FlankPlan::Runner>> able;
		for (const auto& soldier : a_soldiers) {
			const int at = soldier.id == plan.pinner ? -1 : Nearest(soldier.at, 2.0f);
			if (at < 0 || around[at] >= FAR) {
				continue;
			}
			auto path = Descend(around, at);
			// The last place out of sight before the end.
			auto edge = path.size();
			while (edge > 0 && (open[path[edge - 1]] || Distance(Center(path[edge - 1]), target) < LEAST_EDGE)) {
				--edge;
			}
			if (edge == 0) {
				continue;
			}
			path.resize(edge);
			float walk = 0.0f, lane = 0.0f;
			for (std::size_t i = 1; i < path.size(); ++i) {
				const float step = Distance(Center(path[i - 1]), Center(path[i]));
				walk += step;
				lane += InLane(Center(path[i])) ? step : 0.0f;
			}
			const auto  in = Center(path.back());
			const Vec   a{ in.x - target.x, in.y - target.y };
			const float cosine = (a.x * line.x + a.y * line.y) / (std::hypot(a.x, a.y) * length);
			if (walk <= MOST_WALK && lane <= MOST_LANE && cosine <= OTHER_SIDE) {
				able.push_back({ around[at], { soldier.id, Stops(path) } });
			}
		}
		std::ranges::sort(able, {}, [](const auto& a_entry) { return a_entry.first; });
		for (std::size_t i = 0; i < std::min<std::size_t>(able.size(), 2); ++i) {
			plan.runners.push_back(std::move(able[i].second));
		}
		return plan.runners.empty() ? std::nullopt : std::optional{ plan };
	}

	// A picture for tests: one letter per cell and room, a dot for what can't be walked on.
	std::string Draw(const std::vector<std::pair<Vec, char>>& a_marks) const
	{
		std::string out;
		for (int y = SIZE - 1; y >= 0; --y) {
			for (int x = 0; x < SIZE; ++x) {
				const int cell = y * SIZE + x;
				char      sign = label[cell] < 0 ? '.' : IsClosed(rooms[label[cell]]) ? static_cast<char>('a' + label[cell] % 26) : ' ';
				for (const auto& [at, mark] : a_marks) {
					sign = Cell(at) == cell ? mark : sign;
				}
				out += sign;
			}
			out += '\n';
		}
		return out;
	}

private:
	static constexpr float CELL{ 0.35f };
	static constexpr int   SIZE{ static_cast<int>(2 * RADIUS / CELL) };
	static constexpr float FAR{ 1e6f };
	// A gap with less room than this to each side of its middle is a doorway. The navmesh keeps off walls, so a doorway
	// one person wide has about 0.55 m, and the double doors of the killhouse 1.25 m.
	static constexpr float DOOR_HALF{ 0.85f };
	static constexpr float MIN_ROOM{ 6.0f };     // square meters. Smaller pockets belong to the room next to them
	static constexpr float MAX_CLOSED{ 160.0f };  // bigger ones are halls or the outdoors
	static constexpr float MAX_HALL{ 400.0f };
	static constexpr float STEP{ 0.6f };         // height between neighboring cells

	static float Distance(const Vec& a_a, const Vec& a_b) { return std::hypot(a_a.x - a_b.x, a_a.y - a_b.y); }

	int Cell(const Vec& a_at) const
	{
		const int x = static_cast<int>(std::floor((a_at.x - origin.x) / CELL)), y = static_cast<int>(std::floor((a_at.y - origin.y) / CELL));
		return x < 0 || y < 0 || x >= SIZE || y >= SIZE ? -1 : y * SIZE + x;
	}

	Vec Center(int a_cell) const
	{
		return { origin.x + (static_cast<float>(a_cell % SIZE) + 0.5f) * CELL, origin.y + (static_cast<float>(a_cell / SIZE) + 0.5f) * CELL };
	}

	int Nearest(const Vec& a_at, float a_within) const
	{
		const int reach = static_cast<int>(a_within / CELL) + 1;
		const int x = static_cast<int>(std::floor((a_at.x - origin.x) / CELL)), y = static_cast<int>(std::floor((a_at.y - origin.y) / CELL));
		int       best = -1;
		float     shortest = a_within;
		for (int j = std::max(0, y - reach); j <= std::min(SIZE - 1, y + reach); ++j) {
			for (int i = std::max(0, x - reach); i <= std::min(SIZE - 1, x + reach); ++i) {
				const int cell = j * SIZE + i;
				if (const auto d = Distance(a_at, Center(cell)); walkable[cell] && d < shortest) {
					shortest = d;
					best = cell;
				}
			}
		}
		return best;
	}

	float HeightAt(const Vec& a_at) const
	{
		const int cell = Nearest(a_at, 2.0f);
		return cell < 0 ? 0.0f : height[cell];
	}

	template <class F>
	static void ForAround(int a_cell, int a_reach, F a_use)
	{
		const int x = a_cell % SIZE, y = a_cell / SIZE;
		for (int j = std::max(0, y - a_reach); j <= std::min(SIZE - 1, y + a_reach); ++j) {
			for (int i = std::max(0, x - a_reach); i <= std::min(SIZE - 1, x + a_reach); ++i) {
				if (i != x || j != y) {
					a_use(j * SIZE + i);
				}
			}
		}
	}

	// The cells one step away on foot, without cutting corners.
	template <class F>
	void ForNeighbors(int a_cell, F a_use) const
	{
		ForAround(a_cell, 1, [&](int a_next) {
			const int  sideways = a_cell / SIZE * SIZE + a_next % SIZE, upward = a_next / SIZE * SIZE + a_cell % SIZE;
			const bool diagonal = sideways != a_next && upward != a_next;
			if (walkable[a_next] && walkable[sideways] && walkable[upward] && std::abs(height[a_next] - height[a_cell]) < STEP) {
				a_use(a_next, diagonal ? CELL * 1.4142f : CELL);
			}
		});
	}

	void Rasterize(const std::vector<Triangle>& a_triangles, const Vertex& a_place)
	{
		walkable.assign(SIZE * SIZE, 0);
		height.assign(SIZE * SIZE, 0.0f);
		for (const auto& [a, b, c] : a_triangles) {
			const float area = (b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x);
			if (std::abs(area) < 1e-6f) {
				continue;
			}
			const auto Column = [](float a_value, float a_origin) {
				return std::clamp(static_cast<int>(std::floor((a_value - a_origin) / CELL)), 0, SIZE - 1);
			};
			const int x0 = Column(std::min({ a.x, b.x, c.x }), origin.x), x1 = Column(std::max({ a.x, b.x, c.x }), origin.x);
			const int y0 = Column(std::min({ a.y, b.y, c.y }), origin.y), y1 = Column(std::max({ a.y, b.y, c.y }), origin.y);
			for (int y = y0; y <= y1; ++y) {
				for (int x = x0; x <= x1; ++x) {
					const int   cell = y * SIZE + x;
					const auto  p = Center(cell);
					const float v = ((p.x - a.x) * (c.y - a.y) - (p.y - a.y) * (c.x - a.x)) / area;
					const float w = ((b.x - a.x) * (p.y - a.y) - (b.y - a.y) * (p.x - a.x)) / area;
					if (v < -1e-4f || w < -1e-4f || v + w > 1.0001f) {
						continue;
					}
					const float z = a.z + v * (b.z - a.z) + w * (c.z - a.z);
					if (!walkable[cell] || std::abs(z - a_place.z) < std::abs(height[cell] - a_place.z)) {
						walkable[cell] = 1;
						height[cell] = z;
					}
				}
			}
		}
	}

	void KeepReachable()
	{
		const auto walk = Distances(start, -1);
		for (int cell = 0; cell < SIZE * SIZE; ++cell) {
			walkable[cell] = walk[cell] < FAR;
		}
	}

	// On foot to a cell from every other. Room a_closed can't be entered; -1 for none.
	std::vector<float> Distances(int a_to, int a_closed) const
	{
		return Spread({ a_to }, [&](int a_next) { return a_closed < 0 || label[a_next] != a_closed; });
	}

	template <class F>
	std::vector<float> Spread(const std::vector<int>& a_from, F a_allowed) const
	{
		return Spread(a_from, a_allowed, [](int) { return 1.0f; });
	}

	// a_cost: how much a step to a cell counts for.
	template <class F, class G>
	std::vector<float> Spread(const std::vector<int>& a_from, F a_allowed, G a_cost) const
	{
		using Entry = std::pair<float, int>;
		std::vector<float>                                               walk(SIZE * SIZE, FAR);
		std::priority_queue<Entry, std::vector<Entry>, std::greater<>> open;
		for (const int cell : a_from) {
			walk[cell] = 0.0f;
			open.push({ 0.0f, cell });
		}
		while (!open.empty()) {
			const auto [cost, at] = open.top();
			open.pop();
			if (cost > walk[at]) {
				continue;
			}
			ForNeighbors(at, [&](int a_next, float a_step) {
				const float then = cost + a_step * a_cost(a_next);
				if (then < walk[a_next] && a_allowed(a_next)) {
					walk[a_next] = then;
					open.push({ then, a_next });
				}
			});
		}
		return walk;
	}

	// The way from a cell to where the distances start.
	std::vector<int> Descend(const std::vector<float>& a_walk, int a_from) const
	{
		std::vector<int> path{ a_from };
		while (a_walk[path.back()] > 0.0f) {
			int next = path.back();
			ForNeighbors(path.back(), [&](int a_next, float) { next = a_walk[a_next] < a_walk[next] ? a_next : next; });
			if (next == path.back()) {
				break;
			}
			path.push_back(next);
		}
		return path;
	}

	// Enough places along a path that someone who takes the shortest way to each of them in turn stays on it.
	std::vector<Vec> Stops(const std::vector<int>& a_path) const
	{
		constexpr float SAME{ 0.98f };
		constexpr float SAFE{ 3.0f };  // meters. Just before another way gets shorter, both are about as long

		std::vector<Vec> stops;
		std::size_t      at = 0;
		while (at + 1 < a_path.size()) {
			const auto  walk = Distances(a_path[at], -1);
			float       along = 0.0f;
			std::size_t to = at + 1;
			for (std::size_t i = at + 1; i < a_path.size(); ++i) {
				along += Distance(Center(a_path[i - 1]), Center(a_path[i]));
				if (walk[a_path[i]] < SAME * along - CELL / 2) {
					to = std::max(at + 1, to - std::min(to, static_cast<std::size_t>(SAFE / CELL)));
					break;
				}
				to = i;
			}
			at = to;
			stops.push_back(Center(a_path[at]));
		}
		if (stops.empty()) {
			stops.push_back(Center(a_path.back()));
		}
		return stops;
	}

	// How far it is to the nearest place that can't be walked on.
	void MeasureClearance()
	{
		constexpr int REACH{ 4 };
		clearance.assign(SIZE * SIZE, 0.0f);
		for (int cell = 0; cell < SIZE * SIZE; ++cell) {
			if (!walkable[cell]) {
				continue;
			}
			const auto at = Center(cell);
			float      nearest = REACH * CELL;
			ForAround(cell, REACH, [&](int a_other) {
				if (!walkable[a_other]) {
					nearest = std::min(nearest, Distance(at, Center(a_other)));
				}
			});
			clearance[cell] = nearest - CELL / 2;
		}
	}

	// Rooms are the parts with space to every side. The narrow rest goes to whichever room is nearest on foot, so two
	// rooms meet in the middle of their doorway.
	void LabelRooms()
	{
		label.assign(SIZE * SIZE, -1);
		std::vector<std::vector<int>> parts;
		const auto                    Collect = [&](auto a_wanted) {
			for (int first = 0; first < SIZE * SIZE; ++first) {
				if (label[first] >= 0 || !walkable[first] || !a_wanted(first)) {
					continue;
				}
				std::vector<int> part{ first };
				label[first] = static_cast<int>(parts.size());
				for (std::size_t i = 0; i < part.size(); ++i) {
					ForNeighbors(part[i], [&](int a_next, float) {
						if (label[a_next] < 0 && a_wanted(a_next)) {
							label[a_next] = label[first];
							part.push_back(a_next);
						}
					});
				}
				parts.push_back(std::move(part));
			}
		};
		Collect([&](int a_cell) { return clearance[a_cell] >= DOOR_HALF; });
		using Entry = std::pair<float, int>;
		std::priority_queue<Entry, std::vector<Entry>, std::greater<>> open;
		std::vector<float>                                               walk(SIZE * SIZE, FAR);
		for (int cell = 0; cell < SIZE * SIZE; ++cell) {
			if (label[cell] >= 0) {
				walk[cell] = 0.0f;
				open.push({ 0.0f, cell });
			}
		}
		while (!open.empty()) {
			const auto [cost, at] = open.top();
			open.pop();
			if (cost > walk[at]) {
				continue;
			}
			ForNeighbors(at, [&](int a_next, float a_step) {
				if (cost + a_step < walk[a_next]) {
					walk[a_next] = cost + a_step;
					label[a_next] = label[at];
					open.push({ cost + a_step, a_next });
				}
			});
		}
		Collect([](int) { return true; });  // places with no wide part at all

		std::vector<int> count(parts.size(), 0);
		for (const int room : label) {
			if (room >= 0) {
				++count[room];
			}
		}
		// The smallest pocket first, into the neighbor it has the widest opening to.
		while (true) {
			int smallest = -1;
			for (int room = 0; room < static_cast<int>(count.size()); ++room) {
				if (count[room] > 0 && static_cast<float>(count[room]) * CELL * CELL < MIN_ROOM && (smallest < 0 || count[room] < count[smallest])) {
					smallest = room;
				}
			}
			if (smallest < 0) {
				break;
			}
			std::map<int, int> touching;
			for (int cell = 0; cell < SIZE * SIZE; ++cell) {
				if (label[cell] == smallest) {
					ForNeighbors(cell, [&](int a_next, float) {
						if (label[a_next] != smallest) {
							++touching[label[a_next]];
						}
					});
				}
			}
			if (touching.empty()) {
				count[smallest] = 0;  // all there is
				break;
			}
			const int into = std::ranges::max_element(touching, {}, [](const auto& a_entry) { return a_entry.second; })->first;
			std::ranges::replace(label, smallest, into);
			count[into] += count[smallest];
			count[smallest] = 0;
		}
		DescribeRooms(static_cast<int>(parts.size()));
	}

	void DescribeRooms(int a_count)
	{
		std::vector<Vec> sum(a_count);
		std::vector<int> cells(a_count, 0);
		rooms.assign(a_count, {});
		for (int cell = 0; cell < SIZE * SIZE; ++cell) {
			if (const int room = label[cell]; room >= 0) {
				const auto at = Center(cell);
				sum[room].x += at.x;
				sum[room].y += at.y;
				++cells[room];
				const int x = cell % SIZE, y = cell / SIZE;
				rooms[room].cut |= x == 0 || y == 0 || x == SIZE - 1 || y == SIZE - 1;
			}
		}
		std::vector<float> nearest(a_count, FAR);
		for (int room = 0; room < a_count; ++room) {
			rooms[room].id = room;
			rooms[room].area = static_cast<float>(cells[room]) * CELL * CELL;
			sum[room] = { sum[room].x / static_cast<float>(std::max(1, cells[room])), sum[room].y / static_cast<float>(std::max(1, cells[room])) };
		}
		for (int cell = 0; cell < SIZE * SIZE; ++cell) {
			if (const int room = label[cell]; room >= 0 && Distance(Center(cell), sum[room]) < nearest[room]) {
				nearest[room] = Distance(Center(cell), sum[room]);
				rooms[room].center = Center(cell);
			}
		}
		for (int cell = 0; cell < SIZE * SIZE; ++cell) {
			if (const int room = label[cell]; room >= 0) {
				rooms[room].radius = std::max(rooms[room].radius, Distance(Center(cell), rooms[room].center));
			}
		}
	}

	// Whether the straight line stays on walkable floor. Low cover counts as a wall: the navmesh can't tell them apart.
	bool Clear(const Vec& a_from, const Vec& a_to) const
	{
		const int steps = static_cast<int>(Distance(a_from, a_to) / (CELL / 2)) + 1;
		for (int i = 0; i <= steps; ++i) {
			const float f = static_cast<float>(i) / static_cast<float>(steps);
			const int   cell = Cell({ a_from.x + (a_to.x - a_from.x) * f, a_from.y + (a_to.y - a_from.y) * f });
			if (cell < 0 || !walkable[cell]) {
				return false;
			}
		}
		return true;
	}

	std::optional<Squad::Doorway> MakeDoorway(const std::vector<int>& a_group, int a_room, const Vec& a_target) const
	{
		Vec middle, beyond;
		int count = 0;
		for (const int cell : a_group) {
			middle.x += Center(cell).x / static_cast<float>(a_group.size());
			middle.y += Center(cell).y / static_cast<float>(a_group.size());
			ForNeighbors(cell, [&](int a_next, float) {
				if (label[a_next] != a_room) {
					beyond.x += Center(a_next).x;
					beyond.y += Center(a_next).y;
					++count;
				}
			});
		}
		beyond = { beyond.x / static_cast<float>(count), beyond.y / static_cast<float>(count) };
		const float length = std::max(Distance(middle, beyond), 0.01f);
		const Vec   out{ (beyond.x - middle.x) / length, (beyond.y - middle.y) / length };
		const int   door = Nearest(middle, 2.0f);
		const int   front = NearestIf({ middle.x + out.x, middle.y + out.y }, [&](int a_cell) { return label[a_cell] != a_room; });
		const int   inside = NearestIf({ middle.x - out.x * 1.6f, middle.y - out.y * 1.6f }, [&](int a_cell) { return label[a_cell] == a_room; });
		if (door < 0 || front < 0 || inside < 0) {
			return std::nullopt;
		}
		const auto     walk = Distances(front, a_room);
		Squad::Doorway way{ Center(inside), {}, {}, {}, middle, out };
		// Beside the doorway: close, off its axis, and where nobody inside looks straight at them. Not right at the wall: in
		// the game, 90% of those who waited there took over 2.5 s to get going, against 55% of the others.
		constexpr float OFF_WALL{ 0.6f };  // meters
		way.stacks = PickTwo(Center(front), walk, 0.0f, 4.0f, 0.9f, [&](const Vec& a_at, int a_cell) {
			const Vec   to{ a_at.x - middle.x, a_at.y - middle.y };
			const float along = std::abs(to.x * out.y - to.y * out.x), away = to.x * out.x + to.y * out.y;
			const bool  seen = Clear(a_at, a_target) || Clear(a_at, Center(inside));
			return -walk[a_cell] - std::abs(away - 0.8f) - (along < 1.0f ? 3.0f : 0.0f) - (seen ? 5.0f : 0.0f) - (clearance[a_cell] < OFF_WALL ? 3.0f : 0.0f);
		});
		PlaceGoals(way, a_target);
		// Farther back with a view of the doorway, near something to hide behind, but not where the game finds no way out.
		way.posts = PickTwo(Center(front), walk, 2.5f, 8.0f, 2.0f, [&](const Vec& a_at, int a_cell) {
			return -0.3f * walk[a_cell] - 2.0f * clearance[a_cell] - (clearance[a_cell] < SPACE ? 4.0f : 0.0f) - (Clear(a_at, Center(door)) ? 0.0f : 8.0f) - (Clear(a_at, a_target) ? 5.0f : 0.0f);
		});
		return way;
	}

	template <class F>
	int NearestIf(const Vec& a_at, F a_allowed) const
	{
		int   best = -1;
		float shortest = 2.0f;
		for (int cell = 0; cell < SIZE * SIZE; ++cell) {
			if (const auto d = Distance(a_at, Center(cell)); walkable[cell] && d < shortest && a_allowed(cell)) {
				shortest = d;
				best = cell;
			}
		}
		return best;
	}

	// The two best places by score that are a_min to a_max away on foot, and a_apart from each other.
	template <class F>
	std::array<Vec, 2> PickTwo(const Vec& a_fallback, const std::vector<float>& a_walk, float a_min, float a_max, float a_apart, F a_score) const
	{
		std::vector<std::pair<float, int>> scored;
		for (int cell = 0; cell < SIZE * SIZE; ++cell) {
			if (a_walk[cell] >= a_min && a_walk[cell] <= a_max) {
				scored.push_back({ a_score(Center(cell), cell), cell });
			}
		}
		std::array<Vec, 2> picked{ a_fallback, a_fallback };
		if (!scored.empty()) {
			picked[0] = picked[1] = Center(std::ranges::max_element(scored)->second);
			std::erase_if(scored, [&](const auto& a_entry) { return Distance(Center(a_entry.second), picked[0]) < a_apart; });
		}
		if (!scored.empty()) {
			picked[1] = Center(std::ranges::max_element(scored)->second);
		}
		return picked;
	}

	Vec                origin;
	int                start{ -1 };
	std::vector<char>  walkable;
	std::vector<float> height, clearance;
	std::vector<int>   label;  // the room of each cell
	std::vector<Room>  rooms;

	mutable std::map<std::pair<int, int>, std::vector<float>> walks;
};

// The way back to friends, on a floor that holds both ends.
class WayHome : public Retreat::World
{
public:
	WayHome(const std::vector<Floor::Triangle>& a_triangles, const Floor::Vertex& a_from, const Squad::Vec& a_home) :
		floor(a_triangles, a_from), walks(floor.IsValid() ? floor.WalksTo(a_home) : std::vector<float>{})
	{}

	float      Left(const Squad::Vec& a_from) const override { return floor.WalkFrom(walks, a_from); }
	Squad::Vec Stop(const Squad::Vec& a_from, float a_left) const override { return floor.StopOnWay(walks, a_from, a_left); }
	bool       IsValid() const { return !walks.empty(); }

	const Floor floor;

private:
	std::vector<float> walks;
};
