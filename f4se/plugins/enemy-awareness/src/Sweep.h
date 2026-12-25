#pragma once

#include "Squad.h"

#include <algorithm>
#include <cmath>
#include <limits>
#include <map>
#include <optional>
#include <vector>

// Break contact: the player got away. Pairs check the rooms around the place where they were lost, nearest first, and
// the first room from two sides at once. No game code. Meters and seconds.
struct SweepRoom
{
	std::vector<Squad::Vec> doorways;  // where to stand just outside each
	std::vector<Squad::Vec> looks;     // together they show the whole room
	float                   walk{ 0.0f };  // from where the player was lost
};

class Sweep
{
public:
	struct Settings
	{
		float reached{ 1.6f };
		float look{ 1.0f };        // stays this long at each place
		float stepLimit{ 15.0f };  // gives up on a place it can't get to
	};

	enum class Job
	{
		kFree,
		kApproach,
		kLook
	};

	struct Order
	{
		Job        job{ Job::kFree };
		Squad::Vec place;
		int        room{ -1 };
	};

	Settings               settings;
	std::vector<SweepRoom> rooms;

	// a_together: two pairs take the first room, each its own doorway.
	Sweep(std::vector<SweepRoom> a_rooms, bool a_together) :
		rooms(std::move(a_rooms)), visits(rooms.size(), 0), checked(rooms.size(), false), first(a_together ? 2 : 0)
	{}

	// a_walk(from, to): the distance on foot.
	template <class F>
	std::map<int, Order> Think(const std::vector<Squad::Soldier>& a_soldiers, float a_now, F a_walk)
	{
		std::map<int, Order>      orders;
		std::map<int, Squad::Vec> at;
		for (const auto& soldier : a_soldiers) {
			at[soldier.id] = soldier.at;
			orders[soldier.id] = { Job::kFree, soldier.at };
		}
		for (auto& team : teams) {
			std::erase_if(team.members, [&](int a_id) { return !at.contains(a_id); });
			if (team.members.empty() && team.room >= 0) {
				--visits[team.room];  // somebody else has to finish it
			}
		}
		std::erase_if(teams, [](const Team& a_team) { return a_team.members.empty(); });
		PairUp(at);

		for (auto& team : teams) {
			const auto lead = at.at(team.members.front());
			if (team.room >= 0) {
				Advance(team, lead, a_now);
			}
			if (team.room < 0) {
				Pick(team, lead, a_now, a_walk);
			}
			if (team.room < 0) {
				continue;
			}
			const auto& room = rooms[team.room];
			for (std::size_t m = 0; m < team.members.size(); ++m) {
				auto& order = orders[team.members[m]];
				if (team.step == 0) {
					order = { Job::kApproach, room.doorways[team.doorway], team.room };
				} else {
					// The partner looks at the next place, so the two don't stand in one spot.
					order = { Job::kLook, room.looks[(team.step - 1 + m) % room.looks.size()], team.room };
				}
			}
		}
		return orders;
	}

	int  Checked() const { return static_cast<int>(std::ranges::count(checked, true)); }
	bool IsDone() const { return std::ranges::all_of(checked, [](bool a_done) { return a_done; }); }

private:
	struct Team
	{
		std::vector<int> members;
		int              room{ -1 };
		int              doorway{ 0 };
		std::size_t      step{ 0 };  // 0 for the doorway, then the places to look from
		float            since{ 0.0f };
		std::optional<float> there;
	};

	static float Distance(const Squad::Vec& a_a, const Squad::Vec& a_b) { return std::hypot(a_a.x - a_b.x, a_a.y - a_b.y); }

	// Whoever is alone joins the nearest one who is alone, or else the nearest pair.
	void PairUp(const std::map<int, Squad::Vec>& a_at)
	{
		for (const auto& [id, at] : a_at) {
			if (std::ranges::none_of(teams, [&](const Team& a_team) { return std::ranges::contains(a_team.members, id); })) {
				Team team;
				team.members.push_back(id);
				teams.push_back(std::move(team));
			}
		}
		while (true) {
			int   first = -1, second = -1;
			float nearest = std::numeric_limits<float>::max();
			for (std::size_t i = 0; i < teams.size(); ++i) {
				for (std::size_t j = 0; j < teams.size(); ++j) {
					const bool  fits = i != j && teams[j].members.size() == 1 && teams[i].members.size() <= 2 && (teams[i].members.size() == 1 || AloneCount() == 1);
					const float away = Distance(a_at.at(teams[i].members.front()), a_at.at(teams[j].members.front()));
					if (fits && away < nearest) {
						nearest = away;
						first = static_cast<int>(i);
						second = static_cast<int>(j);
					}
				}
			}
			if (first < 0) {
				return;
			}
			if (teams[second].room >= 0) {
				--visits[teams[second].room];
			}
			teams[first].members.push_back(teams[second].members.front());
			teams.erase(teams.begin() + second);
		}
	}

	std::ptrdiff_t AloneCount() const
	{
		return std::ranges::count_if(teams, [](const Team& a_team) { return a_team.members.size() == 1; });
	}

	void Advance(Team& a_team, const Squad::Vec& a_lead, float a_now)
	{
		const auto& room = rooms[a_team.room];
		if (checked[a_team.room] && a_team.step == 0) {  // the others were faster
			Leave(a_team);
			return;
		}
		const auto& place = a_team.step == 0 ? room.doorways[a_team.doorway] : room.looks[a_team.step - 1];
		if (!a_team.there && Distance(a_lead, place) <= settings.reached) {
			a_team.there = a_now;
		}
		// Nobody waits in a doorway, except for the pair at the other one of the first room.
		const float stay = a_team.step == 0 ? (visits[a_team.room] > 1 && !OthersReady(a_team) ? 4.0f : 0.0f) : settings.look;
		if ((a_team.there && a_now - *a_team.there >= stay) || a_now - a_team.since >= settings.stepLimit) {
			a_team.there.reset();
			a_team.since = a_now;
			if (++a_team.step > room.looks.size()) {
				checked[a_team.room] = true;
				Leave(a_team);
			}
		}
	}

	bool OthersReady(const Team& a_team) const
	{
		return std::ranges::all_of(teams, [&](const Team& a_other) {
			return &a_other == &a_team || a_other.room != a_team.room || a_other.step > 0 || a_other.there;
		});
	}

	void Leave(Team& a_team)
	{
		--visits[a_team.room];
		a_team.room = -1;
	}

	template <class F>
	void Pick(Team& a_team, const Squad::Vec& a_lead, float a_now, F a_walk)
	{
		constexpr float FROM_LOST{ 0.7f };  // near where the player was lost counts for a little less than near the pair

		const auto NearestDoorway = [&](int a_room) {
			std::pair<float, int> best{ std::numeric_limits<float>::max(), -1 };
			for (std::size_t d = 0; d < rooms[a_room].doorways.size(); ++d) {
				const bool taken = std::ranges::any_of(teams, [&](const Team& a_other) {
					return &a_other != &a_team && a_other.room == a_room && a_other.doorway == static_cast<int>(d);
				});
				if (!taken) {
					best = std::min(best, { a_walk(a_lead, rooms[a_room].doorways[d]), static_cast<int>(d) });
				}
			}
			return best;
		};
		float best = std::numeric_limits<float>::max();
		for (int room = 0; room < static_cast<int>(rooms.size()); ++room) {
			const int most = room == 0 && started < first ? 2 : 1;
			if (checked[room] || visits[room] >= most) {
				continue;
			}
			const auto [walk, doorway] = NearestDoorway(room);
			const float cost = room == 0 && started < first ? -1.0f : walk + FROM_LOST * rooms[room].walk;
			if (doorway >= 0 && cost < best) {
				best = cost;
				a_team.room = room;
				a_team.doorway = doorway;
			}
		}
		if (a_team.room >= 0) {
			++visits[a_team.room];
			++started;
			a_team.step = 0;
			a_team.since = a_now;
			a_team.there.reset();
		}
	}

	std::vector<Team> teams;
	std::vector<int>  visits;  // how many teams are at each room
	std::vector<bool> checked;
	int               first{ 0 };  // so many pairs go to the first room
	int               started{ 0 };
};
