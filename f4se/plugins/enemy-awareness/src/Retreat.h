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
		float leap{ 6.0f };        // how far past the other one a run ends
		float shortest{ 6.0f };    // and how long it is at least
		float runLimit{ 9.0f };    // then the other one goes, wherever this one is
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
		world(a_world), startedAt(a_now)
	{}

	std::map<int, Order> Think(const std::vector<Squad::Soldier>& a_soldiers, float a_now)
	{
		std::map<int, Order> orders;
		std::map<int, float> left;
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
				run = Run{ *who, world.Stop(At(*who), to), a_now };
			}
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
	};

	static float Distance(const Squad::Vec& a_a, const Squad::Vec& a_b) { return std::hypot(a_a.x - a_b.x, a_a.y - a_b.y); }

	const World&       world;
	float              startedAt{ 0.0f };
	std::optional<Run> run;
	std::optional<int> last;
	State              state{ State::kGoing };
};
