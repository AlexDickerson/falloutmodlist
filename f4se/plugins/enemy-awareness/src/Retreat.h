#pragma once

#include "Squad.h"

#include <algorithm>
#include <cmath>
#include <map>
#include <optional>
#include <vector>

// Only two left: they stop fighting for the place and go back to friends farther off. One runs while the other
// shoots, and then they swap. No game code. Meters and seconds.
class Retreat
{
public:
	struct Settings
	{
		float reached{ 2.0f };
		// Getting going takes an enemy about 2 s each time, so few long runs beat many short ones.
		float leap{ 10.0f };       // how far past the other one a run ends
		float shortest{ 10.0f };   // and how long it is at least
		float runLimit{ 11.0f };    // then the other one goes, wherever this one is
		// Now and then the game pushes an enemy straight at a far place, along a wall, instead of around it. A near place
		// on the way gets them out.
		float stuckAfter{ 5.0f };
		float progress{ 3.0f };    // less than this in that time is stuck
		float nextStop{ 5.0f };
		float home{ 5.0f };        // this close to the friends they have made it
		float totalLimit{ 90.0f };
	};

	enum class Job
	{
		kRun,
		kShoot,  // from where they are
		kHold    // with the friends
	};

	struct Order
	{
		Job        job{ Job::kShoot };
		Squad::Vec place;
	};

	enum class State
	{
		kGoing,
		kHome,
		kFailed
	};

	class World
	{
	public:
		virtual ~World() = default;

		virtual float Left(const Squad::Vec& a_from) const = 0;  // on foot, to the friends
		// The place on the way that is this far from the friends, near something to hide behind.
		virtual Squad::Vec Stop(const Squad::Vec& a_from, float a_left) const = 0;
	};

	Settings settings;

	Retreat(const World& a_world, float a_now) :
		world(a_world), startedAt(a_now), seenAt(a_now)
	{}

	// a_seen: whether any of them sees the player. While nobody does, there is nobody to shoot at, and all run at once.
	std::map<int, Order> Think(const std::vector<Squad::Soldier>& a_soldiers, float a_now, bool a_seen = true)
	{
		constexpr float      OUT_OF_SIGHT{ 1.5f };  // seconds
		std::map<int, Order> orders;
		std::map<int, float> left;
		if (a_seen) {
			seenAt = a_now;
		}
		const bool together = a_now - seenAt > OUT_OF_SIGHT;
		for (const auto& soldier : a_soldiers) {
			left[soldier.id] = world.Left(soldier.at);
		}
		const auto IsHome = [&](int a_id) { return left.at(a_id) <= settings.home; };
		if (state == State::kGoing && !left.empty() && std::ranges::all_of(left, [&](const auto& a_entry) { return IsHome(a_entry.first); })) {
			state = State::kHome;
		} else if (state == State::kGoing && (left.empty() || a_now - startedAt > settings.totalLimit)) {
			state = State::kFailed;
		}

		const auto At = [&](int a_id) { return std::ranges::find(a_soldiers, a_id, &Squad::Soldier::id)->at; };
		if (run && (!left.contains(run->id) || IsHome(run->id) || Distance(At(run->id), run->to) <= settings.reached || a_now - run->since > settings.runLimit)) {
			last = run->id;
			run.reset();
		}
		if (!run && state == State::kGoing) {
			// Not the one who just ran, if there is another. The first to go is the one nearest to the friends.
			std::optional<int> who;
			for (const auto& [id, distance] : left) {
				if (!IsHome(id) && (!who || (*who == last) || (id != last && distance < left.at(*who)))) {
					who = id;
				}
			}
			if (who) {
				float ahead = left.at(*who);  // the farthest one of the others has got
				for (const auto& [id, distance] : left) {
					ahead = std::min(ahead, distance);
				}
				const float to = std::max(0.0f, std::min(ahead - settings.leap, left.at(*who) - settings.shortest));
				run = Run{ *who, world.Stop(At(*who), to), a_now, At(*who), a_now };
			}
		}
		if (run && Distance(At(run->id), run->markAt) >= settings.progress) {
			run->markAt = At(run->id);
			run->markSince = a_now;
		} else if (run && a_now - run->markSince >= settings.stuckAfter) {
			run->to = world.Stop(At(run->id), std::max(0.0f, left.at(run->id) - settings.nextStop));
			run->markSince = a_now;
		}
		if (together && state == State::kGoing) {
			run.reset();
			for (const auto& soldier : a_soldiers) {
				orders[soldier.id] = IsHome(soldier.id) ? Order{ Job::kHold, soldier.at } : Order{ Job::kRun, world.Stop(soldier.at, 0.0f) };
			}
			return orders;
		}
		for (const auto& soldier : a_soldiers) {
			orders[soldier.id] = run && run->id == soldier.id ? Order{ Job::kRun, run->to } :
			                     IsHome(soldier.id)           ? Order{ Job::kHold, soldier.at } :
			                                                    Order{ Job::kShoot, soldier.at };
		}
		return orders;
	}

	State CurrentState() const { return state; }

private:
	struct Run
	{
		int        id{ 0 };
		Squad::Vec to;
		float      since{ 0.0f };
		Squad::Vec markAt;  // the last progress
		float      markSince{ 0.0f };
	};

	static float Distance(const Squad::Vec& a_a, const Squad::Vec& a_b) { return std::hypot(a_a.x - a_b.x, a_a.y - a_b.y); }

	const World&       world;
	float              startedAt{ 0.0f };
	float              seenAt{ 0.0f };
	std::optional<Run> run;
	std::optional<int> last;
	State              state{ State::kGoing };
};
