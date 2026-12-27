#pragma once

#include <algorithm>
#include <array>
#include <cmath>
#include <limits>
#include <map>
#include <optional>
#include <random>
#include <vector>

// The squad's decisions, without any game code, so that they run in the simulator (tools/ai-sim) as well as in the plugin. Places
// are in meters, times in seconds. The world answers questions about the building, and whoever calls Think carries out
// the orders.
namespace Squad
{
	struct Vec
	{
		float x{ 0.0f };
		float y{ 0.0f };
	};

	// A way into the place where the player is.
	struct Doorway
	{
		Vec                inside;  // just past it
		std::array<Vec, 2> stacks;  // outside beside it, out of sight from within
		std::array<Vec, 2> posts;   // outside, with a view of it
		std::array<Vec, 2> goals;   // inside, clear of the doorway, for those who go in
	};

	class World
	{
	public:
		virtual ~World() = default;

		virtual std::vector<Doorway> DoorwaysTo(const Vec& a_place) const = 0;
		// How far it is on foot without passing through the room that a_around is in.
		virtual float Walk(const Vec& a_from, const Vec& a_to, const Vec& a_around) const = 0;
		// Whether two places are in the same room.
		virtual bool IsTogether(const Vec&, const Vec&) const { return false; }
	};

	struct Soldier
	{
		int  id{ 0 };  // any number, also below 0
		Vec  at;
		bool able{ true };  // alive and in the fight
		bool hit{ false };  // since the last call
	};

	enum class Job
	{
		kFree,   // whatever the game does by itself
		kCover,  // watch a doorway from a post
		kStack,  // wait beside the doorway
		kThrow,  // a grenade at the target
		kEnter,
		kFallBack  // out of the room the player came into, and beside a doorway outside
	};

	struct Order
	{
		Job job{ Job::kFree };
		Vec place;
		int doorway{ -1 };
		int step{ 0 };  // counts up with each new phase, so that a repeated order can be told from a new one
	};

	struct Settings
	{
		float waitMin{ 5.0f };       // from all doorways covered to getting ready for the push, which takes about 5 s more
		float waitMax{ 11.0f };
		float hitDelay{ 6.0f };      // a push is put off this long when one of them is hit
		float gatherLimit{ 25.0f };  // stop waiting for someone who never arrives
		float stackLimit{ 6.0f };
		float fuse{ 2.5f };          // from the throw to the push
		float pushTime{ 8.0f };
		// Measured in 37 pushes: about a second to set off, and then a meter per second, stops on the way included. The
		// others wait beside their doorway until the farthest ones are as close, so that all come in together.
		float setOff{ 1.5f };
		float pace{ 1.0f };          // meters per second
		float holdLimit{ 4.0f };
		float followAfter{ 0.0f };  // the partner goes in this long after the first. An enemy takes 0.3 to 8 s to set off,
		                            // so both go at once, and whoever is ready first leads
		int   lossesPerDoorway{ 2 };  // then nobody else goes in there
		bool  grenades{ true };
		bool  support{ true };  // the partner goes in too, instead of covering from the post
	};

	// What a squad does about a player who stays in one place: cover every way in, wait, and push through all at once.
	class Siege
	{
	public:
		enum class Phase
		{
			kGather,
			kWait,
			kStack,
			kFuse,
			kPush
		};

		Settings settings;

		explicit Siege(const World& a_world, unsigned a_seed) :
			world(a_world), random(a_seed) {}

		std::map<int, Order> Think(const std::vector<Soldier>& a_soldiers, const Vec& a_target, float a_now)
		{
			if (!started) {
				started = true;
				target = a_target;
				doorways = world.DoorwaysTo(target);
				teams.resize(doorways.size());
				GiveGround(a_soldiers);
				Enter(Phase::kGather, a_now);
			}
			soldiers.clear();
			bool hit = false;
			for (const auto& soldier : a_soldiers) {
				hit |= soldier.hit;
				if (soldier.able) {
					soldiers[soldier.id] = soldier.at;
				}
			}
			const bool lost = DropCasualties();
			std::erase_if(leaving, [&](const auto& a_entry) { return !soldiers.contains(a_entry.first) || !IsInside(soldiers.at(a_entry.first)); });
			Assign();
			Advance(hit || lost, lost, a_now);
			return Orders(a_now);
		}

		Phase                       CurrentPhase() const { return phase; }
		const std::vector<Doorway>& Doorways() const { return doorways; }
		bool                        IsAnyoneLeaving() const { return !leaving.empty(); }
		// Every time all ways in were covered, and every push.
		std::vector<float> coveredAt, pushedAt;
		// When the push is over: some time after the last ones were let go.
		float PushEndsAt() const { return released + settings.pushTime; }

	private:
		static constexpr float AT_POST{ 2.0f };
		static constexpr float AT_STACK{ 1.2f };

		struct Team
		{
			std::vector<int> members;  // the first goes in first
			int              losses{ 0 };
			bool             going{ false };       // through the doorway, in this push
			std::map<int, float> from;             // how far each was when they were let go
		};

		static float Distance(const Vec& a_a, const Vec& a_b) { return std::hypot(a_a.x - a_b.x, a_a.y - a_b.y); }

		bool IsInside(const Vec& a_at) const { return world.IsTogether(a_at, target); }

		// Whoever is in the room when the player comes in leaves by a doorway they reach first. Without one they stay.
		void GiveGround(const std::vector<Soldier>& a_soldiers)
		{
			for (const auto& soldier : a_soldiers) {
				if (!soldier.able || !IsInside(soldier.at)) {
					continue;
				}
				float best = 0.0f;
				for (std::size_t i = 0; i < doorways.size(); ++i) {
					const float ahead = Distance(target, doorways[i].inside) - Distance(soldier.at, doorways[i].inside);
					if (ahead > best) {
						best = ahead;
						leaving[soldier.id] = static_cast<int>(i);
					}
				}
			}
		}

		void Enter(Phase a_phase, float a_now)
		{
			phase = a_phase;
			since = a_now;
			++step;
		}

		bool DropCasualties()
		{
			bool lost = false;
			for (auto& team : teams) {
				const auto gone = std::erase_if(team.members, [&](int a_id) { return !soldiers.contains(a_id); });
				team.losses += static_cast<int>(gone);
				lost |= gone > 0;
			}
			return lost;
		}

		// First somebody for every doorway, hardest to reach first, and then partners.
		void Assign()
		{
			for (std::size_t size = 1; size <= 2; ++size) {
				while (true) {
					int                bestTeam = -1;
					std::optional<int> bestID;
					float              worst = -1.0f;
					for (std::size_t i = 0; i < teams.size(); ++i) {
						if (teams[i].members.size() >= size) {
							continue;
						}
						std::optional<int> nearest;
						float              shortest = std::numeric_limits<float>::max();
						for (const auto& [id, at] : soldiers) {
							const auto walk = IsFree(id) && !IsInside(at) ? world.Walk(at, doorways[i].posts[0], target) : shortest;
							if (walk < shortest) {
								shortest = walk;
								nearest = id;
							}
						}
						if (nearest && shortest > worst) {
							worst = shortest;
							bestTeam = static_cast<int>(i);
							bestID = nearest;
						}
					}
					if (!bestID) {
						break;
					}
					teams[bestTeam].members.push_back(*bestID);
				}
			}
		}

		bool IsFree(int a_id) const
		{
			return std::ranges::none_of(teams, [&](const Team& a_team) { return std::ranges::contains(a_team.members, a_id); });
		}

		bool MayPush(const Team& a_team) const { return a_team.losses < settings.lossesPerDoorway || teams.size() == 1; }

		bool Covered(bool a_anyone) const
		{
			bool any = false, all = !teams.empty();
			for (std::size_t i = 0; i < teams.size(); ++i) {
				const bool there = std::ranges::any_of(teams[i].members, [&](int a_id) {
					return Distance(soldiers.at(a_id), doorways[i].posts[0]) < AT_POST || Distance(soldiers.at(a_id), doorways[i].posts[1]) < AT_POST;
				});
				any |= there;
				all &= there || teams[i].members.empty();
			}
			return a_anyone ? any : all && any;
		}

		bool Stacked() const
		{
			for (std::size_t i = 0; i < teams.size(); ++i) {
				const auto& members = teams[i].members;
				const auto  pushing = settings.support ? members.size() : std::min<std::size_t>(members.size(), 1);
				for (std::size_t m = 0; MayPush(teams[i]) && m < pushing; ++m) {
					if (Distance(soldiers.at(members[m]), doorways[i].stacks[m]) > AT_STACK) {
						return false;
					}
				}
			}
			return true;
		}

		// Seconds until the first of them is in the room.
		float Arrival(std::size_t a_team) const
		{
			const auto& team = teams[a_team];
			float       best = std::numeric_limits<float>::max();
			for (const int id : team.members) {
				const auto& at = soldiers.at(id);
				if (IsInside(at)) {
					return 0.0f;
				}
				constexpr float ON_THE_WAY{ 0.6f };  // meters
				const float     left = Distance(at, doorways[a_team].inside);
				const auto      from = team.from.find(id);
				const bool      moves = team.going && from != team.from.end() && left < from->second - ON_THE_WAY;
				best = std::min(best, left / settings.pace + (moves ? 0.0f : settings.setOff));
			}
			return best;
		}

		// The team that takes longest goes first, and each other one as soon as it would get there at the same time.
		void Release(float a_now)
		{
			float longest = -1.0f;
			for (std::size_t i = 0; i < teams.size(); ++i) {
				if (!teams[i].members.empty() && MayPush(teams[i]) && (teams[i].going || since == a_now)) {
					longest = std::max(longest, Arrival(i));
				}
			}
			for (std::size_t i = 0; i < teams.size(); ++i) {
				auto& team = teams[i];
				if (team.going || team.members.empty() || !MayPush(team) || (Arrival(i) < longest && a_now - since < settings.holdLimit)) {
					continue;
				}
				team.going = true;
				released = a_now;
				for (const int id : team.members) {
					team.from[id] = Distance(soldiers.at(id), doorways[i].inside);
				}
			}
		}

		void Advance(bool a_disturbed, bool a_lost, float a_now)
		{
			const auto passed = a_now - since;
			switch (phase) {
			case Phase::kGather:
				if (Covered(false) || (passed > settings.gatherLimit && Covered(true))) {
					coveredAt.push_back(a_now);
					wait = std::uniform_real_distribution{ settings.waitMin, settings.waitMax }(random);
					Enter(Phase::kWait, a_now);
				}
				break;
			case Phase::kWait:
				if (a_disturbed) {
					wait = std::max(wait, passed) + settings.hitDelay;
				}
				if (passed >= wait) {
					Enter(Phase::kStack, a_now);
				}
				break;
			case Phase::kStack:
				if (a_lost) {
					Enter(Phase::kGather, a_now);
				} else if (Stacked() || passed > settings.stackLimit || std::ranges::any_of(soldiers, [&](const auto& a_entry) { return IsInside(a_entry.second); })) {
					// Also when one of them couldn't wait: then the others must not leave them alone in there.
					Enter(settings.grenades ? Phase::kFuse : Phase::kPush, a_now);
				}
				break;
			case Phase::kFuse:
				if (passed >= settings.fuse) {
					Enter(Phase::kPush, a_now);
				}
				break;
			case Phase::kPush:
				// A partner doesn't follow a fallen friend through the doorway: they set up again.
				if (a_lost || a_now > PushEndsAt()) {
					Enter(Phase::kGather, a_now);
				}
				break;
			}
			if (phase == Phase::kPush && since == a_now) {
				pushedAt.push_back(a_now);
				released = a_now;
				for (auto& team : teams) {
					team.going = false;
					team.from.clear();
				}
			}
			if (phase == Phase::kPush) {
				Release(a_now);
			}
		}

		std::map<int, Order> Orders(float a_now) const
		{
			std::map<int, Order> orders;
			for (const auto& [id, at] : soldiers) {
				orders[id] = { Job::kFree, at, -1, step };
				if (const auto way = leaving.find(id); way != leaving.end()) {
					orders[id] = { Job::kFallBack, doorways[way->second].stacks[0], way->second, step };
				}
			}
			bool thrown = false;
			for (std::size_t i = 0; i < teams.size(); ++i) {
				const auto& door = doorways[i];
				const auto& team = teams[i];
				for (std::size_t m = 0; m < team.members.size(); ++m) {
					auto& order = orders[team.members[m]];
					order = { Job::kCover, door.posts[m], static_cast<int>(i), step };
					if (!MayPush(team) || phase == Phase::kGather || phase == Phase::kWait) {
						continue;
					}
					const bool follows = m > 0 && settings.support;
					if (m == 0 || follows) {
						const bool goes = phase == Phase::kPush && team.going && (m == 0 || a_now - since >= settings.followAfter);
						order = { goes ? Job::kEnter : Job::kStack, goes ? door.goals[m] : door.stacks[m], static_cast<int>(i), step };
					}
					if (phase == Phase::kFuse && m + 1 == team.members.size() && !thrown) {
						thrown = true;
						order.job = Job::kThrow;
					}
				}
			}
			return orders;
		}

		const World&         world;
		std::mt19937         random;
		bool                 started{ false };
		Vec                  target;
		std::vector<Doorway> doorways;
		std::vector<Team>    teams;
		std::map<int, Vec>   soldiers;
		std::map<int, int>   leaving;  // by which doorway
		Phase                phase{ Phase::kGather };
		float                since{ 0.0f };
		float                wait{ 0.0f };
		float                released{ 0.0f };  // when the last team was let go
		int                  step{ 0 };
	};
}
