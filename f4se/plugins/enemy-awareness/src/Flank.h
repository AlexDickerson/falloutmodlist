#pragma once

#include "Squad.h"

#include <algorithm>
#include <cmath>
#include <map>
#include <vector>

// Pin and flank: the player shot from somewhere and slipped away. One enemy keeps the place they were seen at under
// fire, two others go around to it out of its sight, and come at it together. No game code. Meters and seconds.
struct FlankPlan
{
	struct Runner
	{
		int                      id{ 0 };
		std::vector<Squad::Vec> stops;  // the way around. The last one is where they gather, still out of sight
	};

	Squad::Vec          target;
	int                 pinner{ 0 };
	Squad::Vec          pin;  // where the pinner sees the target from
	std::vector<Runner> runners;
};

class Flank
{
public:
	struct Settings
	{
		float reached{ 2.0f };     // close enough to a stop to go on to the next
		float atTarget{ 2.5f };
		float waitLimit{ 4.0f };   // the first one there waits this long for the second
		float totalLimit{ 30.0f };
		float rushLimit{ 8.0f };
	};

	enum class Job
	{
		kFree,
		kPin,
		kGoAround,
		kWait,
		kComeIn
	};

	struct Order
	{
		Job        job{ Job::kFree };
		Squad::Vec place;
	};

	enum class State
	{
		kGoing,
		kThere,   // one of them stands where the player was
		kFailed
	};

	Settings  settings;
	FlankPlan plan;

	Flank(FlankPlan a_plan, float a_now) :
		plan(std::move(a_plan)), startedAt(a_now), next(plan.runners.size(), 0)
	{}

	std::map<int, Order> Think(const std::vector<Squad::Soldier>& a_soldiers, float a_now)
	{
		std::map<int, Order> orders;
		const auto           Find = [&](int a_id) { return std::ranges::find(a_soldiers, a_id, &Squad::Soldier::id); };
		for (const auto& soldier : a_soldiers) {
			orders[soldier.id] = { Job::kFree, soldier.at };
		}
		if (const auto pinner = Find(plan.pinner); pinner != a_soldiers.end()) {
			orders[plan.pinner] = { Job::kPin, plan.pin };
		}

		std::size_t alive = 0, waiting = 0;
		for (std::size_t i = 0; i < plan.runners.size(); ++i) {
			const auto& runner = plan.runners[i];
			const auto  soldier = Find(runner.id);
			if (soldier == a_soldiers.end()) {
				continue;
			}
			++alive;
			while (next[i] < runner.stops.size() && Distance(soldier->at, runner.stops[next[i]]) <= settings.reached) {
				++next[i];
			}
			const bool gathered = next[i] == runner.stops.size();
			waiting += gathered;
			orders[runner.id] = gathered ? Order{ Job::kWait, runner.stops.back() } : Order{ Job::kGoAround, runner.stops[next[i]] };
		}
		if (alive == 0 || a_now - startedAt > settings.totalLimit) {
			state = State::kFailed;
			return orders;
		}
		if (waiting > 0 && !firstThere) {
			firstThere = a_now;
		}
		if (!cameAt && firstThere && (waiting == alive || a_now - *firstThere >= settings.waitLimit)) {
			cameAt = a_now;
		}
		if (cameAt) {
			for (std::size_t i = 0; i < plan.runners.size(); ++i) {
				const auto soldier = Find(plan.runners[i].id);
				if (soldier == a_soldiers.end() || next[i] < plan.runners[i].stops.size()) {
					continue;  // a latecomer still goes around, and not into the pinner's fire
				}
				orders[soldier->id] = { Job::kComeIn, plan.target };
				if (Distance(soldier->at, plan.target) <= settings.atTarget) {
					state = State::kThere;
				}
			}
			if (state == State::kGoing && a_now - *cameAt > settings.rushLimit) {
				state = State::kFailed;
			}
		}
		return orders;
	}

	State                CurrentState() const { return state; }
	std::optional<float> CameAt() const { return cameAt; }

private:
	static float Distance(const Squad::Vec& a_a, const Squad::Vec& a_b) { return std::hypot(a_a.x - a_b.x, a_a.y - a_b.y); }

	float                    startedAt{ 0.0f };
	std::vector<std::size_t> next;  // the stop each runner heads for
	std::optional<float>     firstThere, cameAt;
	State                    state{ State::kGoing };
};
