#include "Squads.h"

#include "Floor.h"
#include "Game.h"
#include "Orders.h"

#include <array>
#include <chrono>
#include <cstdlib>
#include <functional>
#include <future>
#include <memory>
#include <set>

namespace
{
	using Squad::Job;
	using Squad::Vec;

	constexpr float THINK_SECONDS{ 0.25f };
	constexpr float SETTLED_SECONDS{ 3.0f };   // the player counts as holed up after this long in one room
	constexpr float STALE_SECONDS{ 45.0f };    // older sightings are left to the search
	constexpr float FLOOR_DISTANCE{ 10.0f };   // meters. A sighting farther from the last floor needs a new one
	constexpr float REBUILD_SECONDS{ 5.0f };
	constexpr float SAME_ROOM{ 1.5f };         // meters between two answers for the middle of a room
	constexpr float SHOT_SECONDS{ 6.0f };      // how fresh a shot has to be for going around to where it came from
	constexpr float SAME_PLACE{ 5.0f };        // meters. Seen farther from there, the player has moved on
	constexpr float LOST_SECONDS{ 8.0f };      // without a sight or a sound of the player, before they check the rooms
	constexpr float GLIMPSE_SECONDS{ 4.0f };   // seen for less than this, the player could be in any room
	constexpr float ALARM_HOLD{ 20.0f };       // after somebody found a body they hold the doorways, before they check the rooms
	constexpr float RUSHED{ 9.0f };            // meters between the player and somebody in the same room
	constexpr std::size_t MOST_DOORWAYS{ 4 };  // more than that is no room to hole up in

	Vec ToMeters(const Point& a_point) { return { a_point.x / Game::UNITS_PER_METER, a_point.y / Game::UNITS_PER_METER }; }

	float Distance(const Vec& a_a, const Vec& a_b) { return std::hypot(a_a.x - a_b.x, a_a.y - a_b.y); }

	const char* Describe(Job a_job)
	{
		switch (a_job) {
		case Job::kCover:
			return "watch";
		case Job::kEnter:
			return "enter";
		case Job::kFallBack:
			return "fall back through";
		default:
			return "line up at";
		}
	}

	// How close to the ordered place an enemy has to be, in game units.
	float Radius(Job a_job)
	{
		switch (a_job) {
		case Job::kCover:
			return 96.0f;
		case Job::kEnter:
			return 70.0f;
		default:
			return 56.0f;
		}
	}

	// An order in the game's terms.
	// Fast tests set this variable, and the game then runs several times faster than real time. Waiting for a worker
	// thread costs game time there that it doesn't cost in play, so the game waits for the worker instead.
	bool IsFastTest()
	{
		static const bool isFast = [] {
			std::array<char, 16> text{};
			const auto           length = REX::W32::GetEnvironmentVariableA("IRONMAN_FIXED_STEP", text.data(), static_cast<std::uint32_t>(text.size()));
			return length > 0 && length < text.size() && std::atof(text.data()) > 0.0;
		}();
		return isFast;
	}

	// Something a worker thread works out.
	template <class T>
	class Plan
	{
	public:
		// The time is logged by whoever takes the result, so that the worker never touches the log while the game closes.
		template <class F>
		void Start(const char* a_name, F a_work)
		{
			name = a_name;
			future = std::async(std::launch::async, [work = std::move(a_work)]() {
				const auto start = std::chrono::steady_clock::now();
				T          result = work();
				return std::pair{ std::move(result), std::chrono::duration<float, std::milli>(std::chrono::steady_clock::now() - start).count() };
			});
		}

		bool valid() const { return future.valid(); }

		bool IsDone() const { return future.wait_for(std::chrono::seconds(0)) == std::future_status::ready; }
		bool IsReady() const { return future.wait_for(std::chrono::milliseconds(IsFastTest() ? 500 : 0)) == std::future_status::ready; }

		T get()
		{
			auto [result, time] = future.get();
			REX::INFO("planning {} took {:.1f} ms", name, time);
			return std::move(result);
		}

	private:
		const char*                      name{ "" };
		std::future<std::pair<T, float>> future;
	};

	struct Command
	{
		std::string what;  // "watch doorway 2 at", for the log and to tell a new order from a repeated one
		Vec         place;
		float       radius{ 0.0f };    // game units
		bool        now{ false };      // don't wait for the game's next update
		int         inRoom{ -1 };      // it counts as done only in this room
		int         notThrough{ -1 };  // the way there may not lead through this room
		std::vector<Vec> instead;      // where to go if there is no way to the place, before looking for others near it
	};

	// How an enemy carries out its latest order, for the log. This is how the plan's basic assumption gets measured.
	struct Progress
	{
		Command      command;  // nothing for those who stay back
		float        since{ 0.0f };
		float        distance{ 0.0f };  // meters, at the start
		float        left{ 0.0f };
		bool         moved{ false };
		bool         arrived{ false };
		bool         refused{ false };
		bool         noPath{ false };  // the game gave up on the way to the latest place
		Vec          place;            // where the enemy is sent: the order's place, or another one near it
		float        height{ 0.0f };   // game units, for those who stay back
		std::optional<Vec> judged;       // the place that direct was worked out for
		bool         direct{ false };  // walks straight there, not from cover to cover
		std::vector<Vec> tried;
		std::size_t skipped{ 0 };  // how many of those, from the front, were known to be blocked
		std::vector<Vec> stops;  // on the way to the order's place, itself included
		Plan<std::vector<Vec>> way;  // the stops, while a worker thread looks for a way around a room
		std::size_t      stop{ 0 };
		Vec              stoodAt;
		float            stoodSince{ 0.0f };
		bool             stood{ false };  // already logged
		bool             asked{ false };  // already logged why it doesn't set off
	};

	struct Trial
	{
		bool keepsOff, offWall, straight;
	};

	struct Fight
	{
		std::optional<Trial>                      trial;           // only in fast tests
		bool                                      straight{ true };  // into a room, not from cover to cover
		std::shared_ptr<const Floor>              floor;
		Plan<std::shared_ptr<const Floor>> building;
		Vec                                       floorAt;
		float                                     builtAt{ -REBUILD_SECONDS };

		std::optional<Floor::Room> room;  // where the player seems to be
		std::optional<Vec>         roomFrom;  // worked out from this sighting
		bool                       roomFollowed{ false };
		float                      roomSince{ 0.0f };
		float                      doneWith{ -1.0f };  // the time of the last sighting that needs no plan any more
		// Rolled once per fight.
		std::optional<bool> willing, flankWilling, sweepWilling, fallBackWilling, retreatWilling;
		std::vector<Vec>           hopeless;           // rooms that no plan works for, by their middle

		std::unique_ptr<Squad::Siege> siege;
		std::optional<Flank>                  flank;
		Plan<std::optional<FlankPlan>> flankPlan;
		std::optional<Awareness::Noise>       shotDone;           // the last shot that needs no plan any more
		int                                   flankMoves{ 0 };    // how often the player turned up somewhere else
		int                                   flankSeen{ -1 };    // whether they had started coming in, for the log

		std::optional<Sweep>                sweep;
		Plan<std::vector<SweepRoom>> sweepPlan;
		float                               sweepDone{ -1.0f };  // the time of the last trace that needs no sweep any more
		int                                 roomsChecked{ 0 };
		std::optional<Vec>                  searched;  // the room they just went into and found empty

		std::set<RE::TESFormID>               known;  // everyone who has been in this fight
		std::set<int>                         last;   // those who go back to their friends
		std::shared_ptr<const WayHome>        wayHome;
		std::optional<Retreat>                retreat;  // refers to wayHome
		Plan<std::shared_ptr<const WayHome>> retreatPlan;
		bool                                  retreatDone{ false };
		std::optional<float>                  homeSince;

		std::optional<Vec>   playerRoom;  // the middle of the room the player is really in, only to tell who came to whom
		std::optional<float> rushedAt;    // when the player came into a room with some of them in it
		float                gaveUpAt{ -1000.0f };

		// A plan keeps the floor it was made on.
		bool HasPlan() const { return retreat || retreatPlan.valid() || siege || flank || flankPlan.valid() || sweep || sweepPlan.valid(); }

		Point                         target;
		std::size_t                   pushes{ 0 };
		float                         gatherSince{ 0.0f };
		float                         pushEnd{ 0.0f };
		std::map<int, Progress>       progress;
		std::map<int, float>          health;
		std::map<int, float>          freed;  // when someone was last moved out of a tight spot
		float                         lastSeen{ 0.0f };
		float                         watched{ 0.0f };  // how long someone followed the player, the last time they did
		float                         watchedAt{ -1000.0f };
	};

	Squads::Settings                settings;
	auto&                           fights = *new std::map<Awareness::Key, Fight>;  // never destroyed: when the game quits, a worker may be gone already
	std::optional<Awareness::Noise> alarm;  // where the last body was found
	std::optional<Awareness::Noise> fell;   // where somebody died and nobody has found the body yet
	std::minstd_rand                randomness{ std::random_device{}() };

	// Places inside doorways that the game found no way to. In the tests such a place stayed that way for every enemy until
	// the game closed, often after somebody had stood there for a while. Forgotten in another cell and after loading a save.
	struct DeadPlaces
	{
		static constexpr float       REACH{ 1.0f };  // meters
		static constexpr std::size_t MOST{ 64 };

		bool IsNear(const Vec& a_at) const
		{
			return std::ranges::any_of(places, [&](const Place& a_place) { return a_place.isDead && Distance(a_place.at, a_at) < REACH; });
		}

		// The fault can also be where the enemy stands. So unless it's certain, a place is dead once two enemies failed.
		void Add(const Vec& a_at, int a_enemy, bool a_isCertain)
		{
			const auto it = std::ranges::find_if(places, [&](const Place& a_place) { return Distance(a_place.at, a_at) < REACH; });
			if (it != places.end()) {
				it->isDead |= a_isCertain || it->enemy != a_enemy;
			} else if (places.size() < MOST) {
				places.push_back({ a_at, a_enemy, a_isCertain });
			}
		}

		struct Place
		{
			Vec  at;
			int  enemy{ 0 };  // the first who found no way there
			bool isDead{ false };
		};

		RE::TESFormID      cell{ 0 };
		std::vector<Place> places;
	};
	DeadPlaces dead;

	// What the enemy's animations and the part of the game that moves it are doing, for the log.
	std::string DescribeBody(const RE::Actor& a_actor)
	{
		static const std::array SWITCHES{ RE::BSFixedString("bAnimationDriven"), RE::BSFixedString("bGraphDriven"), RE::BSFixedString("bAllowRotation"),
			RE::BSFixedString("bFreezeRotationUpdate"), RE::BSFixedString("bIsSynced"), RE::BSFixedString("bDisableAttackReady"),
			RE::BSFixedString("bPathingInterruptibleIdle"), RE::BSFixedString("bForceIdleStop") };
		static const std::array NUMBERS{ RE::BSFixedString("iSyncIdleLocomotion"), RE::BSFixedString("iSyncTurnState"), RE::BSFixedString("iSyncGunDown"),
			RE::BSFixedString("iSyncSightedState"), RE::BSFixedString("iSyncReadyAlertRelaxed") };

		std::string text;
		for (const auto& name : SWITCHES) {
			bool value = false;
			if (!a_actor.GetGraphVariableImplBool(name, value)) {
				text += std::format("{} ?, ", name.c_str());
			} else if (value) {
				text += std::format("{}, ", name.c_str());
			}
		}
		for (const auto& name : NUMBERS) {
			std::int32_t value = 0;
			text += a_actor.GetGraphVariableImplInt(name, value) ? std::format("{} {}, ", name.c_str(), value) : std::format("{} ?, ", name.c_str());
		}
		if (const auto process = a_actor.currentProcess ? a_actor.currentProcess->middleHigh : nullptr) {
			const auto IdOf = [](const RE::TESForm* a_form) { return a_form ? a_form->GetFormID() : 0; };
			text += std::format("idle {:08X}, last idle {:08X}, speed wanted {:.0f}, animated {:.0f}, ", IdOf(process->currentIdle), IdOf(process->lastIdlePlayed),
				process->desiredSpeed, process->animationSpeed);
		}
		if (const auto mover = a_actor.movementController.get()) {
			text += std::format("mover type {} next {}, direct {}, planner {}, motion {}, messages {}, ", mover->movementType, mover->pendingMotionType,
				mover->directControl, mover->plannerDirectControl, mover->motionDriven, mover->messages.size());
		}
		return text + std::format("gun {}, moving {:04X}, heading {:.0f}", static_cast<std::uint32_t>(a_actor.gunState),
			static_cast<std::uint32_t>(a_actor.moveMode), a_actor.GetAngleZ() * 57.2958f);
	}

	// The walkable floor near a place. Copied here, because the game may change it while the worker thread reads.
	std::vector<Floor::Triangle> CopyFloor(const RE::TESObjectCELL& a_cell, const Point& a_place)
	{
		constexpr float HEIGHT{ 20.0f };

		std::vector<Floor::Triangle> triangles;
		if (!a_cell.navMeshes) {
			return triangles;
		}
		const auto place = ToMeters(a_place);
		for (const auto& mesh : a_cell.navMeshes->navMeshes) {
			if (!mesh) {
				continue;
			}
			for (const auto& from : mesh->triangles) {
				if (from.IsDeleted() || std::ranges::any_of(from.vertices, [&](std::uint16_t a_vertex) { return a_vertex >= mesh->vertices.size(); })) {
					continue;
				}
				Floor::Triangle triangle;
				bool            near = false;
				for (std::size_t i = 0; i < triangle.size(); ++i) {
					const auto& at = mesh->vertices[from.vertices[i]].location;
					triangle[i] = { at.x / Game::UNITS_PER_METER, at.y / Game::UNITS_PER_METER, at.z / Game::UNITS_PER_METER };
					near |= std::abs(triangle[i].x - place.x) < Floor::RADIUS && std::abs(triangle[i].y - place.y) < Floor::RADIUS &&
					        std::abs(triangle[i].z - a_place.z / Game::UNITS_PER_METER) < HEIGHT;
				}
				if (near) {
					triangles.push_back(triangle);
				}
			}
		}
		return triangles;
	}

	// Destroying the result of a running worker waits for it. At a load or a door nobody should, so it's kept until done.
	auto& leftovers = *new std::vector<std::function<bool()>>;

	template <class T>
	void Abandon(Plan<T>& a_plan)
	{
		if (a_plan.valid()) {
			leftovers.push_back([plan = std::make_shared<Plan<T>>(std::move(a_plan))]() { return plan->IsDone(); });
		}
	}

	// For a plan that is still being made. The worker writes to the floor's cache, so the fight gets a new floor, and
	// whatever runs on the old one ends.
	template <class T>
	void Drop(Fight& a_fight, Plan<T>& a_plan)
	{
		if (a_plan.valid()) {
			Abandon(a_plan);
			a_fight.siege.reset();
			a_fight.flank.reset();
			a_fight.sweep.reset();
			a_fight.room.reset();
			a_fight.floor.reset();
			a_fight.builtAt = -REBUILD_SECONDS;
		}
	}

	void Abandon(Fight& a_fight)
	{
		Abandon(a_fight.building);
		Abandon(a_fight.flankPlan);
		Abandon(a_fight.sweepPlan);
		Abandon(a_fight.retreatPlan);
		for (auto& [id, progress] : a_fight.progress) {
			Abandon(progress.way);
		}
	}

	class Planner
	{
	public:
		struct Soldier
		{
			Awareness::Member            member;
			RE::NiPointer<RE::Actor> actor;
			int                          id;
			Vec                          at;
		};

		Planner(const RE::TESObjectCELL& a_cell, float a_now, std::vector<Squads::Suspicion>& a_suspicions,
			std::unordered_map<Awareness::Key, Orders::Area>& a_orders) :
			cell(a_cell),
			now(a_now), suspicions(a_suspicions), orders(a_orders)
		{}

		void Think(Fight& a_fight, const std::vector<Soldier>& a_soldiers)
		{
			const float passed = std::min(now - std::exchange(a_fight.lastSeen, now), 1.0f);
			for (const auto& soldier : a_soldiers) {
				a_fight.known.insert(soldier.member.report.formID);
			}
			if (a_fight.retreat || a_fight.retreatPlan.valid()) {
				GoHome(a_fight, a_soldiers);
				return;
			}
			if (ShouldRetreat(a_fight, a_soldiers) && PlanRetreat(a_fight, a_soldiers)) {
				return;
			}
			if (LookForFallen(a_fight, a_soldiers)) {
				return;
			}
			WatchRooms(a_fight, a_soldiers, now);
			const Awareness::Member* newest = nullptr;
			bool                     followed = false;
			for (const auto& soldier : a_soldiers) {
				followed |= soldier.member.following;
				if (Awareness::IsSighting(soldier.member.sighting) && (!newest || soldier.member.sighting.time > newest->sighting.time)) {
					newest = &soldier.member;
				}
			}
			if (followed) {
				a_fight.watched = (now - a_fight.watchedAt > LOST_SECONDS ? 0.0f : a_fight.watched) + passed;
				a_fight.watchedAt = now;
			}
			const bool isBusy = a_fight.siege || a_fight.flank || a_fight.flankPlan.valid();
			const bool isAlarmed = alarm && now >= alarm->time && now - alarm->time < STALE_SECONDS;
			if (newest && !(isAlarmed && !followed && !isBusy && alarm->time > newest->sighting.time)) {
				Locate(a_fight, newest->sighting, followed);
			} else if (isAlarmed) {
				// They know about a body and nothing newer.
				const Awareness::Belief body{ alarm->place, alarm->time, Awareness::Source::kNoise, {} };
				Locate(a_fight, body, false);
				if (a_fight.sweep || a_fight.sweepPlan.valid()) {
					CheckRooms(a_fight, a_soldiers, false);
				} else if (ShouldSweep(a_fight, a_soldiers, body, false)) {
					PlanSweep(a_fight, a_soldiers, body);
				}
				return;
			}
			if (a_fight.flank || a_fight.flankPlan.valid()) {
				GoAround(a_fight, a_soldiers, followed);
			} else if (a_fight.sweep || a_fight.sweepPlan.valid()) {
				CheckRooms(a_fight, a_soldiers, followed);
			} else if (a_fight.siege) {
				Continue(a_fight, a_soldiers, followed);
			} else if (newest && ShouldGoAround(a_fight, a_soldiers, newest->sighting, followed)) {
				PlanGoingAround(a_fight, a_soldiers);
			} else if (newest && (IsRushed(a_fight, a_soldiers, newest->sighting, followed) || ShouldStart(a_fight, a_soldiers, newest->sighting))) {
				Start(a_fight, a_soldiers, newest->sighting);
			} else if (newest && ShouldSweep(a_fight, a_soldiers, newest->sighting, followed)) {
				PlanSweep(a_fight, a_soldiers, newest->sighting);
			}
		}

		static void End(Fight& a_fight, const char* a_reason)
		{
			REX::INFO("the squad stands down: {}", a_reason);
			a_fight.siege.reset();
			a_fight.flank.reset();
			a_fight.sweep.reset();
			a_fight.retreat.reset();
			a_fight.homeSince.reset();
			for (auto& [id, progress] : a_fight.progress) {
				Abandon(progress.way);
			}
			a_fight.progress.clear();
			a_fight.health.clear();
			a_fight.room.reset();
			a_fight.roomFrom.reset();
		}

	private:
		// Keeps a floor around the newest sighting, and works out which room the player is in.
		void Locate(Fight& a_fight, const Awareness::Belief& a_belief, bool a_followed) const
		{
			const auto at = ToMeters(a_belief.position);
			if (a_fight.building.valid()) {
				if (!a_fight.building.IsReady()) {
					return;
				}
				auto floor = a_fight.building.get();
				if (!a_fight.HasPlan()) {
					a_fight.floor = floor->IsValid() ? std::move(floor) : nullptr;
					a_fight.room.reset();
					a_fight.roomFrom.reset();
				}
			}
			if (a_fight.HasPlan()) {
				return;
			}
			if (!a_fight.floor || Distance(a_fight.floorAt, at) > FLOOR_DISTANCE) {
				if (now - a_fight.builtAt >= REBUILD_SECONDS) {
					a_fight.builtAt = now;
					a_fight.floorAt = at;
					a_fight.building.Start("the floor", [triangles = CopyFloor(cell, a_belief.position), place = Floor::Vertex{ at.x, at.y, a_belief.position.z / Game::UNITS_PER_METER }]() {
						return std::make_shared<const Floor>(triangles, place);
					});
				}
				return;
			}

			// While someone follows the player, their room is known. After that it is worked out once.
			if (std::exchange(a_fight.roomFollowed, a_followed) == a_followed && a_fight.roomFrom && Distance(*a_fight.roomFrom, at) < 0.1f) {
				return;
			}
			a_fight.roomFrom = at;
			auto room = std::optional{ a_fight.floor->RoomAt(at) };
			if (!Floor::IsClosed(*room)) {
				const Vec heading{ a_belief.heading.x / Game::UNITS_PER_METER, a_belief.heading.y / Game::UNITS_PER_METER };
				room = a_followed ? std::nullopt : a_fight.floor->GuessRoom(at, heading, friends);
			}
			if (!room || !a_fight.room || room->id != a_fight.room->id) {
				a_fight.roomSince = now;
			}
			a_fight.room = room;
		}

		bool ShouldStart(const Fight& a_fight, const std::vector<Soldier>& a_soldiers, const Awareness::Belief& a_belief) const
		{
			const auto shot = LatestShot(a_soldiers);
			if (shot && shot->time - a_belief.time > SHOT_SECONDS && Distance(ToMeters(shot->place), ToMeters(a_belief.position)) > SAME_PLACE) {
				return false;  // they have heard the player somewhere else since
			}
			if (a_fight.room && a_fight.floor && a_fight.watched < GLIMPSE_SECONDS && a_fight.floor->RoomAt(ToMeters(a_belief.position)).id != a_fight.room->id) {
				return false;  // the room is only a guess from a glimpse: better go through all of them
			}
			return settings.enabled && a_fight.room && a_fight.floor && a_soldiers.size() >= 2 && now - a_fight.roomSince >= SETTLED_SECONDS &&
			       now - a_belief.time < STALE_SECONDS && a_belief.time > a_fight.doneWith && a_fight.willing.value_or(true) &&
			       std::ranges::none_of(a_fight.hopeless, [&](const Vec& a_room) { return Distance(a_room, a_fight.room->center) < SAME_ROOM; }) &&
			       std::ranges::none_of(a_soldiers, [&](const Soldier& a_soldier) { return a_fight.floor->RoomAt(a_soldier.at).id == a_fight.room->id; });
		}

		static void WatchRooms(Fight& a_fight, const std::vector<Soldier>& a_soldiers, float a_now)
		{
			if (!a_fight.floor) {
				return;
			}
			const auto room = a_fight.floor->RoomAt(ToMeters(Game::ToPoint(RE::PlayerCharacter::GetSingleton()->GetPosition())));
			if (room.id < 0 || (a_fight.playerRoom && Distance(*a_fight.playerRoom, room.center) < SAME_ROOM)) {
				return;
			}
			a_fight.playerRoom = room.center;
			const bool rushed = std::ranges::any_of(a_soldiers, [&](const Soldier& a_soldier) { return a_fight.floor->RoomAt(a_soldier.at).id == room.id; });
			a_fight.rushedAt = rushed ? std::optional{ a_now } : std::nullopt;
		}

		// The nearest one goes to where somebody fell. Left to the game, they stop short of it and give up.
		bool LookForFallen(Fight& a_fight, const std::vector<Soldier>& a_soldiers)
		{
			constexpr float CURIOUS_SECONDS{ 30.0f }, EARSHOT{ 30.0f };  // meters

			if (!fell || now < fell->time || now - fell->time > CURIOUS_SECONDS || a_fight.HasPlan() ||
				std::ranges::any_of(a_soldiers, [](const Soldier& a_soldier) { return a_soldier.member.following || Awareness::IsSighting(a_soldier.member.sighting); })) {
				return false;
			}
			// They came because of something else, or have heard the player somewhere else since.
			const auto  place = ToMeters(fell->place);
			const auto& nearest = *std::ranges::min_element(a_soldiers, {}, [&](const Soldier& a_soldier) { return Distance(a_soldier.at, place); });
			if (const auto noise = LatestShot(a_soldiers); Distance(nearest.at, place) > EARSHOT || (noise && noise->time > fell->time && Distance(ToMeters(noise->place), place) > SAME_PLACE)) {
				return false;
			}
			Locate(a_fight, { fell->place, fell->time, Awareness::Source::kNoise, {} }, false);
			if (a_fight.floor && Distance(a_fight.floorAt, place) <= FLOOR_DISTANCE) {
				Carry(a_fight, nearest, { "look where somebody fell at", place, 70.0f, true });
			}
			return true;
		}

		// Four or more started this, and now two or one are left.
		bool ShouldRetreat(Fight& a_fight, const std::vector<Soldier>& a_soldiers) const
		{
			if (!settings.retreat || a_fight.retreatDone || a_soldiers.size() > 2 || a_fight.known.size() < 4) {
				return false;
			}
			const auto dead = std::ranges::count_if(a_fight.known, [](RE::TESFormID a_id) {
				const auto actor = RE::TESForm::GetFormByID<RE::Actor>(a_id);
				return !actor || actor->IsDead(false);
			});
			return dead + a_soldiers.size() >= a_fight.known.size() && IsWilling(a_fight.retreatWilling, settings.retreatShare, "go back to friends");
		}

		// To the nearest friend who isn't in this fight and is far enough away to make a difference.
		bool PlanRetreat(Fight& a_fight, const std::vector<Soldier>& a_soldiers)
		{
			constexpr float LEAST{ 15.0f }, MOST{ 42.0f };  // meters. A floor reaches 45 m

			a_fight.retreatDone = true;
			const auto lists = RE::ProcessLists::GetSingleton();
			const RE::Actor* friendly = nullptr;
			const Soldier*   first = nullptr;
			float            nearest = MOST;
			for (const auto& handle : lists->highActorHandles) {
				const auto actor = handle.get();
				if (!actor || actor->IsDead(false) || actor->GetParentCell() != &cell || actor.get() == RE::PlayerCharacter::GetSingleton() ||
					a_fight.known.contains(actor->GetFormID()) || !Game::AreFriends(*a_soldiers.front().actor, *actor)) {
					continue;
				}
				const auto at = ToMeters(Game::ToPoint(actor->GetPosition()));
				for (const auto& soldier : a_soldiers) {
					constexpr float STOREY{ 2.0f };  // meters
					const float     up = std::abs(actor->GetPosition().z - soldier.actor->GetPosition().z) / Game::UNITS_PER_METER;
					if (const float away = Distance(soldier.at, at); away < nearest && up < STOREY) {
						nearest = away;
						friendly = actor.get();
						first = &soldier;
					}
				}
			}
			if (!friendly || nearest < LEAST) {
				REX::INFO("the last {} have no friends to go back to", a_soldiers.size());
				return false;
			}
			if (a_fight.siege || a_fight.flank || a_fight.sweep) {
				End(a_fight, "too few are left");
			}
			Drop(a_fight, a_fight.flankPlan);
			Drop(a_fight, a_fight.sweepPlan);
			Abandon(a_fight.building);  // around another place
			a_fight.last.clear();
			for (const auto& soldier : a_soldiers) {
				a_fight.last.insert(soldier.id);
			}
			const auto from = Game::ToPoint(first->actor->GetPosition());
			a_fight.target = Game::ToPoint(friendly->GetPosition());
			a_fight.floorAt = ToMeters(from);
			a_fight.retreatPlan.Start("the retreat", [triangles = CopyFloor(cell, from), place = Floor::Vertex{ a_fight.floorAt.x, a_fight.floorAt.y, from.z / Game::UNITS_PER_METER }, home = ToMeters(a_fight.target)]() {
				return std::make_shared<const WayHome>(triangles, place, home);
			});
			return true;
		}

		void GoHome(Fight& a_fight, const std::vector<Soldier>& a_soldiers)
		{
			constexpr float HOLD{ 60.0f };  // seconds with their friends before they are on their own again

			if (a_fight.retreatPlan.valid()) {
				if (!a_fight.retreatPlan.IsReady()) {
					return;
				}
				a_fight.wayHome = a_fight.retreatPlan.get();
				if (!a_fight.wayHome->IsValid() || std::ranges::any_of(a_soldiers, [&](const Soldier& a_soldier) {
						return a_fight.last.contains(a_soldier.id) && a_fight.wayHome->Left(a_soldier.at) > Floor::RADIUS * 4;
					})) {
					REX::INFO("the last {} find no way to their friends", a_fight.last.size());
					a_fight.floor.reset();
					a_fight.builtAt = -REBUILD_SECONDS;
					return;
				}
				a_fight.floor = std::shared_ptr<const Floor>(a_fight.wayHome, &a_fight.wayHome->floor);
				a_fight.retreat.emplace(*a_fight.wayHome, now);
				REX::INFO("the last {} go back to their friends at ({:.0f}, {:.0f})", a_fight.last.size(), a_fight.target.x, a_fight.target.y);
				for (const auto& soldier : a_soldiers) {
					if (Say(soldier, 0x25)) {
						break;
					}
				}
			}
			std::vector<Soldier> last;
			std::ranges::copy_if(a_soldiers, std::back_inserter(last), [&](const Soldier& a_soldier) { return a_fight.last.contains(a_soldier.id); });
			const bool seen = std::ranges::any_of(last, [](const Soldier& a_soldier) { return a_soldier.member.following; });
			const auto wanted = a_fight.retreat->Think(ToSquad(a_fight, last), now, seen);
			const auto state = a_fight.retreat->CurrentState();
			if (state == Retreat::State::kFailed) {
				End(a_fight, last.empty() ? "the last ones are dead" : "they don't get to their friends");
				return;
			}
			if (state == Retreat::State::kHome && !a_fight.homeSince) {
				a_fight.homeSince = now;
				REX::INFO("the last {} are with their friends", last.size());
			}
			if (a_fight.homeSince && (last.empty() || now - *a_fight.homeSince > HOLD)) {
				End(a_fight, "they have held with their friends long enough");
				return;
			}
			// Friends who join in hold their place. Otherwise they walk off to the fight just as the last ones arrive.
			constexpr float WITH_THEM{ 20.0f };  // meters
			for (const auto& soldier : a_soldiers) {
				if (!a_fight.last.contains(soldier.id) && (a_fight.progress.contains(soldier.id) || Distance(soldier.at, ToMeters(a_fight.target)) <= WITH_THEM)) {
					StayBack(a_fight, soldier);
				}
			}
			for (const auto& soldier : last) {
				const auto& order = wanted.at(soldier.id);
				if (order.job == Retreat::Job::kRun) {
					Carry(a_fight, soldier, { "run back to", order.place, 70.0f, true });
				} else {
					StayBack(a_fight, soldier);
				}
			}
		}

		// Calls out the plan. 0x25 is falling back, 0x27 going around.
		static bool Say(const Soldier& a_soldier, int a_line)
		{
			constexpr int MOVES{ 3 };

			const bool said = Game::Say(*a_soldier.actor, MOVES, a_line);
			REX::INFO("{:08X} calls out {}: {}", a_soldier.member.report.formID, a_line == 0x25 ? "\"falling back\"" : "\"going around\"", said ? "yes" : "no voice line");
			return said;
		}

		// The player came into a room with one or two of them in it, and there are others to close the doors behind.
		bool IsRushed(Fight& a_fight, const std::vector<Soldier>& a_soldiers, const Awareness::Belief& a_belief, bool a_followed) const
		{
			if (!settings.enabled || !settings.fallBack || !a_followed || !a_fight.floor || !a_fight.room || a_soldiers.size() < 3 || a_belief.time <= a_fight.doneWith ||
				!a_fight.willing.value_or(true) || std::ranges::any_of(a_fight.hopeless, [&](const Vec& a_room) { return Distance(a_room, a_fight.room->center) < SAME_ROOM; })) {
				return false;
			}
			// Not if they came to the player, as after their own push, and not over and over.
			constexpr float FRESH{ 6.0f }, PAUSE{ 45.0f };  // seconds
			if (!a_fight.rushedAt || now - *a_fight.rushedAt > FRESH || now - a_fight.gaveUpAt < PAUSE) {
				return false;
			}
			const auto at = ToMeters(a_belief.position);
			int        inside = 0;
			bool       isClose = false;
			for (const auto& soldier : a_soldiers) {
				if (a_fight.floor->RoomAt(soldier.at).id == a_fight.room->id) {
					++inside;
					isClose |= Distance(soldier.at, at) < RUSHED;
				}
			}
			return inside >= 1 && inside <= 2 && isClose && a_fight.floor->RoomAt(at).id == a_fight.room->id &&
			       IsWilling(a_fight.fallBackWilling, settings.fallBackShare, "fall back from the player");
		}

		static bool IsWilling(std::optional<bool>& a_willing, float a_share, const char* a_what)
		{
			if (!a_willing) {
				a_willing = std::uniform_real_distribution{ 0.0f, 1.0f }(randomness) < a_share;
				if (!*a_willing) {
					REX::INFO("the squad could {} but won't in this fight", a_what);
				}
			}
			return *a_willing;
		}

		// Each enemy notices a shot when it next looks, up to two seconds later.
		static bool IsSame(const Awareness::Noise& a_done, const Awareness::Noise& a_shot)
		{
			constexpr float SECONDS{ 3.0f }, METERS{ 1.5f };
			return a_shot.time <= a_done.time ||
			       (a_shot.time - a_done.time < SECONDS && Distance(ToMeters(a_done.place), ToMeters(a_shot.place)) < METERS);
		}

		// The alarm over a body is a noise at that place, which they hear up to 3 s later.
		static bool IsOwnCall(const Awareness::Noise& a_noise)
		{
			constexpr float LATE{ 4.0f };
			return alarm && a_noise.time >= alarm->time && a_noise.time < alarm->time + LATE && Distance(ToMeters(a_noise.place), ToMeters(alarm->place)) < SAME_PLACE;
		}

		// The latest shot any of them heard. Those who see the player don't get one.
		static std::optional<Awareness::Noise> LatestShot(const std::vector<Soldier>& a_soldiers)
		{
			std::optional<Awareness::Noise> latest;
			for (const auto& soldier : a_soldiers) {
				if (const auto& noise = soldier.member.noise; noise && !IsOwnCall(*noise) && (!latest || noise->time > latest->time)) {
					latest = noise;
				}
			}
			return latest;
		}

		// The player shot at them from outside a small room, somebody saw it, and now nobody sees the player.
		bool ShouldGoAround(Fight& a_fight, const std::vector<Soldier>& a_soldiers, const Awareness::Belief& a_belief, bool a_followed) const
		{
			const auto shot = LatestShot(a_soldiers);
			if (!settings.flank || a_followed || !a_fight.floor || a_soldiers.size() < 3 || !shot || (a_fight.shotDone && IsSame(*a_fight.shotDone, *shot)) ||
				now - shot->time > SHOT_SECONDS || std::abs(shot->time - a_belief.time) > SHOT_SECONDS) {
				return false;
			}
			const auto at = ToMeters(shot->place);
			const auto room = a_fight.floor->RoomAt(at);
			if (room.id < 0 || Floor::IsClosed(room) || Distance(at, a_fight.floorAt) > FLOOR_DISTANCE * 2 ||
				std::ranges::any_of(a_soldiers, [&](const Soldier& a_soldier) { return Distance(a_soldier.at, at) < SAME_PLACE; })) {
				return false;
			}
			return IsWilling(a_fight.flankWilling, settings.flankShare, "go around to where the player shot from");
		}

		void PlanGoingAround(Fight& a_fight, const std::vector<Soldier>& a_soldiers) const
		{
			const auto shot = LatestShot(a_soldiers);
			a_fight.shotDone = shot;
			a_fight.flankMoves = 0;
			std::optional<int> witness;
			float              seenAt = shot->time - SHOT_SECONDS;
			for (const auto& soldier : a_soldiers) {
				if (const auto& belief = soldier.member.sighting; belief.source == Awareness::Source::kDetected && belief.time > seenAt) {
					seenAt = belief.time;
					witness = soldier.id;
				}
			}
			PlanGoingAround(a_fight, a_soldiers, shot->place, witness);
		}

		static void PlanGoingAround(Fight& a_fight, const std::vector<Soldier>& a_soldiers, const Point& a_place, std::optional<int> a_witness)
		{
			a_fight.target = a_place;
			a_fight.flankPlan.Start("the way around", [floor = a_fight.floor, target = ToMeters(a_place), squad = ToSquad(a_fight, a_soldiers), a_witness]() {
				return floor->PlanFlank(target, squad, a_witness);
			});
		}

		void GoAround(Fight& a_fight, const std::vector<Soldier>& a_soldiers, bool a_followed)
		{
			if (a_fight.flankPlan.valid()) {
				if (!a_fight.flankPlan.IsReady()) {
					return;
				}
				const auto plan = a_fight.flankPlan.get();
				if (!plan) {
					REX::INFO("the squad finds no way around to where the player shot from");
					return;
				}
				a_fight.flank.emplace(*plan, now);
				a_fight.flankSeen = 0;
				REX::INFO("the squad goes around to ({:.0f}, {:.0f}), where the player shot from: {} go, {} enemies", a_fight.target.x, a_fight.target.y,
					plan->runners.size(), a_soldiers.size());
				for (const auto& soldier : a_soldiers) {
					if (std::ranges::contains(plan->runners, soldier.id, &FlankPlan::Runner::id) && Say(soldier, 0x27)) {
						break;
					}
				}
			}
			const auto target = ToMeters(a_fight.target);
			for (const auto& soldier : a_soldiers) {
				const auto& belief = soldier.member.belief;
				if (soldier.member.following && Distance(ToMeters(belief.position), target) > SAME_PLACE) {
					// Whoever ran into the player keeps them busy, and others go around to the new place.
					constexpr int MOST_MOVES{ 4 };
					const auto    room = a_fight.floor->RoomAt(ToMeters(belief.position));
					const bool    again = a_fight.flankMoves < MOST_MOVES && a_soldiers.size() >= 3 && room.id >= 0 && !Floor::IsClosed(room);
					End(a_fight, again ? "the player is somewhere else, so they go around to there" : "the player is somewhere else");
					if (again) {
						++a_fight.flankMoves;
						PlanGoingAround(a_fight, a_soldiers, belief.position, soldier.id);
					}
					return;
				}
			}
			const auto wanted = a_fight.flank->Think(ToSquad(a_fight, a_soldiers), now);
			if (a_fight.flank->CameAt() && std::exchange(a_fight.flankSeen, 1) == 0) {
				REX::INFO("the ones who went around come in");
			}
			if (const auto state = a_fight.flank->CurrentState(); state != Flank::State::kGoing) {
				End(a_fight, state == Flank::State::kFailed ? "nobody gets around to the place" :
							 a_followed                      ? "they fight the player at close range" :
															   "the player is gone from there");
				return;
			}
			for (const auto& soldier : a_soldiers) {
				const auto& order = wanted.at(soldier.id);
				switch (order.job) {
				case Flank::Job::kPin:
					Carry(a_fight, soldier, { "pin the place from", order.place, 160.0f });
					break;
				case Flank::Job::kGoAround:
					Carry(a_fight, soldier, { "go around by", order.place, 56.0f, true });
					break;
				case Flank::Job::kWait:
					Carry(a_fight, soldier, { "wait out of sight at", order.place, 56.0f });
					break;
				case Flank::Job::kComeIn:
					Carry(a_fight, soldier, { "come in at", order.place, 70.0f, true });
					break;
				default:
					StayBack(a_fight, soldier);
				}
			}
		}

		// When any of them last saw or heard the player.
		static float LatestTrace(const std::vector<Soldier>& a_soldiers, const Awareness::Belief& a_newest)
		{
			const auto shot = LatestShot(a_soldiers);
			return shot ? std::max(shot->time, a_newest.time) : a_newest.time;
		}

		static bool IsAlarm(const Awareness::Belief& a_belief) { return a_belief.source == Awareness::Source::kNoise; }

		// Nobody knows where the player went, and there is no better plan.
		bool ShouldSweep(Fight& a_fight, const std::vector<Soldier>& a_soldiers, const Awareness::Belief& a_belief, bool a_followed) const
		{
			const float trace = LatestTrace(a_soldiers, a_belief);
			if (!settings.sweep || a_followed || !a_fight.floor || a_soldiers.size() < 2 || trace <= a_fight.sweepDone || now - trace < (IsAlarm(a_belief) && trace == a_belief.time ? 0.0f : LOST_SECONDS)) {
				return false;
			}
			return IsWilling(a_fight.sweepWilling, settings.sweepShare, "check the rooms in pairs");
		}

		void PlanSweep(Fight& a_fight, const std::vector<Soldier>& a_soldiers, const Awareness::Belief& a_belief) const
		{
			a_fight.sweepDone = LatestTrace(a_soldiers, a_belief);
			const auto shot = LatestShot(a_soldiers);
			const auto lost = shot && shot->time > a_belief.time ? shot->place : a_belief.position;
			a_fight.target = lost;
			const auto searched = std::exchange(a_fight.searched, std::nullopt);
			a_fight.roomsChecked = searched ? -1 : 0;  // tells CheckRooms that the first room is done
			a_fight.sweepPlan.Start("the search", [floor = a_fight.floor, lost = ToMeters(lost), searched]() {
				return floor->PlanSweep(lost, searched);
			});
		}

		void CheckRooms(Fight& a_fight, const std::vector<Soldier>& a_soldiers, bool a_followed)
		{
			if (a_fight.sweepPlan.valid()) {
				if (!a_fight.sweepPlan.IsReady()) {
					return;
				}
				auto rooms = a_fight.sweepPlan.get();
				if (rooms.empty()) {
					REX::INFO("the squad finds no rooms to check around ({:.0f}, {:.0f})", a_fight.target.x, a_fight.target.y);
					return;
				}
				REX::INFO("the squad lost the player at ({:.0f}, {:.0f}) and checks {} rooms in pairs, {} enemies", a_fight.target.x, a_fight.target.y,
					rooms.size(), a_soldiers.size());
				for (std::size_t i = 0; i < rooms.size(); ++i) {
					const auto look = ToPoint(a_fight, rooms[i].looks.front());
					REX::INFO("  room {} at ({:.0f}, {:.0f}), {} doorways, {:.0f} m away", i + 1, look.x, look.y, rooms[i].doorways.size(), rooms[i].walk);
				}
				a_fight.sweep.emplace(std::move(rooms), std::exchange(a_fight.roomsChecked, 0) == 0);
				if (alarm && alarm->time == a_fight.sweepDone) {
					a_fight.sweep->settings.hold = ALARM_HOLD - (now - alarm->time);
					REX::INFO("  first they hold the doorways for {:.0f} s", a_fight.sweep->settings.hold);
				}
			}
			if (a_followed) {
				End(a_fight, "they found the player");
				return;
			}
			for (const auto& soldier : a_soldiers) {
				const auto& belief = soldier.member.sighting;
				if ((Awareness::IsSighting(belief) && belief.time > a_fight.sweepDone) || (soldier.member.noise && soldier.member.noise->time > a_fight.sweepDone && !IsOwnCall(*soldier.member.noise))) {
					End(a_fight, "somebody saw or heard the player");
					return;
				}
			}
			if (a_soldiers.size() < 2) {
				End(a_fight, "only one is left");
				return;
			}
			const auto& floor = *a_fight.floor;
			const auto  wanted = a_fight.sweep->Think(ToSquad(a_fight, a_soldiers), now, [&](const Vec& a_from, const Vec& a_to) {
				return floor.Walk(a_from, a_to, Floor::NOWHERE);
			});
			if (const int checked = a_fight.sweep->Checked(); std::exchange(a_fight.roomsChecked, checked) != checked) {
				REX::INFO("the squad has checked {} of {} rooms", checked, a_fight.sweep->rooms.size());
			}
			if (a_fight.sweep->IsDone()) {
				End(a_fight, "all rooms are checked");
				return;
			}
			for (const auto& soldier : a_soldiers) {
				const auto& order = wanted.at(soldier.id);
				if (order.job == Sweep::Job::kHold) {
					Carry(a_fight, soldier, { std::format("hold doorway {} at", order.room + 1), order.place, 70.0f });
				} else if (order.job == Sweep::Job::kApproach) {
					Carry(a_fight, soldier, { std::format("go to room {} by", order.room + 1), order.place, 70.0f });
				} else if (order.job == Sweep::Job::kLook) {
					Carry(a_fight, soldier, { std::format("check room {} at", order.room + 1), order.place, 70.0f });
				} else if (const auto it = a_fight.progress.find(soldier.id); it != a_fight.progress.end()) {
					Finish(it->second, soldier.member.report.formID);  // nothing left for them: they look around on their own
					a_fight.progress.erase(it);
				}
			}
		}

		void Start(Fight& a_fight, const std::vector<Soldier>& a_soldiers, const Awareness::Belief& a_belief)
		{
			a_fight.doneWith = a_belief.time;
			if (!IsWilling(a_fight.willing, settings.share, "cover the player's room")) {
				return;
			}
			const auto& room = *a_fight.room;
			const auto  seen = a_fight.floor->RoomAt(ToMeters(a_belief.position)).id == room.id;
			const auto  target = seen ? ToMeters(a_belief.position) : room.center;
			auto        siege = std::make_unique<Squad::Siege>(*a_fight.floor, static_cast<unsigned>(randomness()));
			siege->settings.grenades = false;  // there is no way to order a throw yet
			if (IsFastTest()) {
				// Each change in half of the fights, so that a single long test tells which of them help.
				if (!a_fight.trial) {
					std::bernoulli_distribution coin;
					a_fight.trial = Trial{ coin(randomness), coin(randomness), coin(randomness) };
				}
				const auto& trial = *a_fight.trial;
				siege->settings.keepOff = trial.keepsOff ? Squad::KEEP_OFF : 0.0f;
				siege->settings.offWall = trial.offWall ? Squad::OFF_WALL : 0.0f;
				a_fight.straight = trial.straight;
				REX::INFO("trial: keeps off the player {:d}, waits off the wall {:d}, walks straight in {:d}", trial.keepsOff, trial.offWall, trial.straight);
			}
			siege->Think(ToSquad(a_fight, a_soldiers), target, now);
			const auto& doorways = siege->Doorways();
			if (doorways.empty() || doorways.size() > MOST_DOORWAYS) {
				a_fight.hopeless.push_back(room.center);
				REX::INFO("the player's room has {} doorways, so the squad has no plan for it", doorways.size());
				return;
			}
			a_fight.siege = std::move(siege);
			a_fight.target = ToPoint(a_fight, target);
			a_fight.pushes = 0;
			a_fight.gatherSince = now;
			REX::INFO("the squad covers a room of {:.0f} square meters around ({:.0f}, {:.0f}): {} doorways, {} enemies, the player {}", room.area,
				a_fight.target.x, a_fight.target.y, doorways.size(), a_soldiers.size(), seen ? "was seen there" : "is probably there");
			if (a_fight.siege->IsAnyoneLeaving()) {
				a_fight.gaveUpAt = now;
				REX::INFO("the player rushes in, and whoever is in the room gives it up");
				for (const auto& soldier : a_soldiers) {
					if (a_fight.floor->RoomAt(soldier.at).id == room.id && Say(soldier, 0x25)) {
						break;
					}
				}
			}
			for (std::size_t i = 0; i < doorways.size(); ++i) {
				const auto inside = ToPoint(a_fight, doorways[i].inside);
				REX::INFO("  doorway {} at ({:.0f}, {:.0f})", i + 1, inside.x, inside.y);
			}
			if (!seen) {
				for (const auto& soldier : a_soldiers) {
					if (!soldier.member.following) {
						suspicions.push_back({ soldier.member.report.enemy, a_fight.target });
					}
				}
			}
		}

		void Continue(Fight& a_fight, const std::vector<Soldier>& a_soldiers, bool a_followed)
		{
			const auto RoomOf = [&](const Vec& a_at) { return a_fight.floor->RoomAt(a_at).id; };
			const int  room = RoomOf(ToMeters(a_fight.target));
			for (const auto& soldier : a_soldiers) {
				const auto& belief = soldier.member.sighting;
				if (!Awareness::IsSighting(belief) || belief.time <= a_fight.doneWith) {
					continue;
				}
				if (RoomOf(ToMeters(belief.position)) != room) {
					End(a_fight, "the player is somewhere else");
					return;
				}
				a_fight.doneWith = belief.time;
				// Until somebody has seen them in there, the target is only the middle of the room.
				a_fight.target = ToPoint(a_fight, ToMeters(belief.position));
			}
			if (a_soldiers.size() < 2) {
				End(a_fight, "only one is left");
				return;
			}

			const auto wanted = a_fight.siege->Think(ToSquad(a_fight, a_soldiers), ToMeters(a_fight.target), now);
			const auto pushes = a_fight.siege->pushedAt.size();
			if (std::exchange(a_fight.pushes, pushes) != pushes) {
				REX::INFO("the squad goes in");
				a_fight.pushEnd = now + a_fight.siege->settings.pushTime;
			}
			if (pushes > 0 && (now >= a_fight.pushEnd || a_fight.siege->CurrentPhase() != Squad::Siege::Phase::kPush)) {
				const auto inside = std::ranges::count_if(a_soldiers, [&](const Soldier& a_soldier) { return RoomOf(a_soldier.at) == room; });
				if (inside > 0) {
					REX::INFO("{} of the squad are in the room", inside);
					if (!a_followed) {
						a_fight.searched = ToMeters(a_fight.target);
					}
					End(a_fight, a_followed ? "they fight the player at close range" : "the room is empty");
					return;
				}
			}
			if (a_fight.siege->CurrentPhase() != Squad::Siege::Phase::kGather) {
				a_fight.gatherSince = now;
			} else if (now - a_fight.gatherSince > a_fight.siege->settings.gatherLimit + 5.0f) {
				a_fight.hopeless.push_back(a_fight.floor->RoomAt(ToMeters(a_fight.target)).center);
				End(a_fight, "nobody gets to a doorway");
				return;
			}
			for (const auto& soldier : a_soldiers) {
				const auto& order = wanted.at(soldier.id);
				if (order.job == Job::kFree) {
					StayBack(a_fight, soldier);
				} else {
					const bool enters = order.job == Job::kEnter, leaves = order.job == Job::kFallBack;
					Command    command{ std::format("{} doorway {} at", Describe(order.job), order.doorway + 1), order.place, Radius(order.job), enters || leaves, enters ? room : -1, enters || leaves ? -1 : room, {} };
					if (enters) {
						// The spot just inside, where the game nearly always finds a way. The partner's place mostly fails too.
						command.instead = { a_fight.siege->Doorways()[order.doorway].inside };
					}
					Carry(a_fight, soldier, command);
				}
			}
		}

		void Carry(Fight& a_fight, const Soldier& a_soldier, const Command& a_order)
		{
			constexpr float PASSED{ 2.0f };  // meters from a stop on the way

			auto&      progress = a_fight.progress[a_soldier.id];
			const auto formID = a_soldier.member.report.formID;
			auto       left = Distance(a_soldier.at, a_order.place);
			if (progress.command.what != a_order.what || Distance(progress.command.place, a_order.place) > 0.1f) {
				Finish(progress, formID);
				progress = {};
				progress.command = a_order;
				progress.since = now;
				progress.distance = progress.left = left;
				progress.stops = { a_order.place };
				if (a_order.notThrough >= 0) {
					progress.way.Start("a detour", [floor = a_fight.floor, from = a_soldier.at, to = a_order.place, room = a_order.notThrough]() {
						return floor->WayAround(from, to, room);
					});
				}
				progress.place = progress.stops.front();
				if (dead.IsNear(progress.place)) {
					const auto live = std::ranges::find_if(a_order.instead, [](const Vec& a_at) { return !dead.IsNear(a_at); });
					progress.tried.push_back(progress.place);
					progress.tried.insert(progress.tried.end(), a_order.instead.begin(), live);
					progress.place = live != a_order.instead.end() ? *live : a_fight.floor->Another(progress.tried);
					const auto place = ToPoint(a_fight, progress.place);
					REX::INFO("{:08X} goes to ({:.0f}, {:.0f}) instead, because the game found no way there before", formID, place.x, place.y);
				}
				progress.skipped = progress.tried.size();
				progress.stoodAt = a_soldier.at;
				progress.stoodSince = now;
				const auto place = ToPoint(a_fight, a_order.place);
				REX::INFO("{:08X} ordered to {} ({:.0f}, {:.0f}), {:.1f} m away", formID, a_order.what, place.x, place.y, left);
			}
			if (progress.way.valid() && progress.way.IsReady()) {
				if (auto stops = progress.way.get(); stops.size() > 1) {
					progress.stops = std::move(stops);
					progress.place = progress.stops.front();
					progress.tried.clear();
					progress.height = 0.0f;
					REX::INFO("{:08X} goes around the player's room", formID);
				}
			}
			if (progress.stop + 1 < progress.stops.size() && Distance(a_soldier.at, progress.stops[progress.stop]) <= PASSED) {
				progress.place = progress.stops[++progress.stop];
				progress.tried.clear();
				progress.height = 0.0f;
			}
			const auto key = a_soldier.member.report.enemy;
			const auto radius = a_order.radius;
			auto       place = ToPoint(a_fight, progress.place);
			if (std::exchange(progress.noPath, false)) {
				constexpr std::size_t MOST_TRIES{ 3 };
				if (progress.height == 0.0f) {
					dead.Add(progress.place, a_soldier.id, a_order.inRoom >= 0);
				}
				progress.tried.push_back(progress.place);
				const bool stay = progress.tried.size() > MOST_TRIES + progress.skipped;
				const auto nth = progress.tried.size() - 1;
				progress.place = stay ? a_soldier.at : nth < a_order.instead.size() ? a_order.instead[nth] : a_fight.floor->Another(progress.tried);
				place = ToPoint(a_fight, progress.place);
				if (stay && Free(a_fight, a_soldier)) {
					progress.tried.clear();
					progress.place = progress.stops[progress.stop];
					place = ToPoint(a_fight, progress.place);
				} else if (stay) {
					place.z = a_soldier.actor->GetPosition().z;
					progress.height = place.z;
				}
				REX::INFO("{:08X} finds no way there and is sent to ({:.0f}, {:.0f}, {:.0f}){}", formID, place.x, place.y, place.z,
					progress.height != 0.0f ? ", where it stands" : "");
			} else if (progress.height != 0.0f) {
				place.z = progress.height;
			}
			if (progress.way.valid()) {
				// They wait for the way around, or they would start straight through the player's room.
				const auto at = a_soldier.actor->GetPosition();
				place = { at.x, at.y, at.z };
			}
			if (!progress.judged || Distance(*progress.judged, progress.place) > 0.1f) {
				// Straight walks to a place close to the player found no way far more often than walks from cover to cover.
				constexpr float CLOSE{ 2.5f };
				progress.judged = progress.place;
				progress.direct = a_fight.straight && a_order.inRoom >= 0 && Distance(progress.place, ToMeters(a_fight.target)) >= CLOSE;
			}
			orders[key] = { place, radius, a_order.now || progress.stop > 0, progress.direct };
			if (progress.stop + 1 == progress.stops.size()) {
				left = Distance(a_soldier.at, progress.place);
			}

			const auto passed = now - progress.since;
			const bool there = progress.height == 0.0f && left <= radius / Game::UNITS_PER_METER + 0.2f && progress.stop + 1 == progress.stops.size() &&
			                   (a_order.inRoom < 0 || a_fight.floor->RoomAt(a_soldier.at).id == a_order.inRoom);
			if (!progress.arrived && there) {
				progress.arrived = true;
				REX::INFO("{:08X} is there after {:.1f} s", formID, passed);
			} else if (!progress.moved && !progress.arrived && left < progress.distance - 0.7f) {
				progress.moved = true;
				REX::INFO("{:08X} sets off after {:.1f} s, walk: {}", formID, passed, Orders::WalkSince(key, progress.since));
			}
			if (!progress.refused && passed > 2.0f && !Orders::IsTaken(key)) {
				progress.refused = true;
				REX::INFO("{:08X} can't take orders: {}", formID, Orders::Describe(a_soldier.actor->combatController));
			}
			if (a_order.inRoom >= 0 && !progress.moved && !progress.arrived) {
				REX::INFO("{:08X} body at {:.2f} s, {:.2f} m left: {}", formID, passed, left, DescribeBody(*a_soldier.actor));
			}
			if (progress.arrived || Distance(a_soldier.at, progress.stoodAt) > 0.4f) {
				progress.stoodAt = a_soldier.at;
				progress.stoodSince = now;
				progress.stood = false;
			} else if (a_order.inRoom >= 0 && !progress.asked && Orders::IsTaken(key) && now - progress.stoodSince > 0.35f) {
				if (const auto doing = Orders::Doing(*a_soldier.actor)) {
					progress.asked = true;
					REX::INFO("{:08X} doesn't set off after {:.1f} s, walk: {}, busy with: {}", formID, passed, Orders::WalkSince(key, progress.since), *doing);
				}
			} else if (a_order.now && !progress.stood && now - progress.stoodSince > 1.0f) {
				progress.stood = true;
				const auto& actor = *a_soldier.actor;
				REX::INFO("{:08X} stands still for {:.1f} s on the way: gun {}, weapon {}, knocked {}, staggered {}, interacting {}, stance {}, moving {:04X}, {}", formID,
					now - progress.stoodSince, static_cast<std::uint32_t>(actor.gunState), static_cast<std::uint32_t>(actor.weaponState),
					static_cast<std::uint32_t>(actor.knockState), static_cast<std::uint32_t>(actor.staggered),
					static_cast<std::uint32_t>(actor.interactingState), static_cast<std::uint32_t>(actor.stance), static_cast<std::uint32_t>(actor.moveMode),
					Orders::Describe(a_soldier.actor->combatController));
			}
			progress.distance = std::max(progress.distance, left);  // some take a step back first
			progress.left = left;
		}

		// Whether the player might see this place. Walls are ignored, so this says yes too often.
		static bool IsInView(const Vec& a_at)
		{
			constexpr float FAR_AWAY{ 25.0f }, HALF_VIEW{ 0.5f };  // meters, and the cosine of 60 degrees

			const auto  player = RE::PlayerCharacter::GetSingleton();
			const auto  from = ToMeters(Game::ToPoint(player->GetPosition()));
			const float away = Distance(from, a_at);
			const float heading = player->GetAngleZ();  // clockwise from north
			return away < 1.0f || (away < FAR_AWAY && (std::sin(heading) * (a_at.x - from.x) + std::cos(heading) * (a_at.y - from.y)) > HALF_VIEW * away);
		}

		// From a corner between furniture and a wall the game finds no way to anywhere during a fight, so an enemy can be
		// stuck there for a minute. They are moved a step or two, unless the player could see it.
		bool Free(Fight& a_fight, const Soldier& a_soldier) const
		{
			constexpr float PAUSE{ 10.0f };

			const auto [it, isFirst] = a_fight.freed.try_emplace(a_soldier.id, now);
			if (a_soldier.member.following || (!isFirst && now - it->second < PAUSE)) {
				return false;
			}
			it->second = now;
			const auto open = a_fight.floor->OutOfTightSpot(a_soldier.at);
			if (!open || IsInView(a_soldier.at) || IsInView(*open)) {
				return false;
			}
			const auto place = ToPoint(a_fight, *open);
			auto&      actor = *a_soldier.actor;
			// Not to another storey, and not while they lie, stagger or sit.
			if (std::abs(place.z - actor.GetPosition().z) > Game::UNITS_PER_METER || static_cast<std::uint32_t>(actor.knockState) != 0 ||
				static_cast<std::uint32_t>(actor.staggered) != 0 || static_cast<std::uint32_t>(actor.interactingState) != 0) {
				return false;
			}
			REX::INFO("{:08X} is stuck in a tight spot and is moved {:.1f} m to ({:.0f}, {:.0f})", a_soldier.member.report.formID,
				Distance(a_soldier.at, *open), place.x, place.y);
			actor.SetPosition({ place.x, place.y, place.z }, true);
			return true;
		}

		// Those without a doorway fight from where they are, so that nobody wanders into the room before the others go in.
		void StayBack(Fight& a_fight, const Soldier& a_soldier)
		{
			constexpr float ROOM_TO_MOVE{ 256.0f }, LEAST{ 96.0f };
			constexpr float OFF_DOORWAY{ 2.0f };  // meters

			const auto formID = a_soldier.member.report.formID;
			auto [it, isNew] = a_fight.progress.try_emplace(a_soldier.id);
			auto& progress = it->second;
			if (isNew || !progress.command.what.empty()) {
				Finish(progress, formID);
				progress = {};
				progress.noPath = true;
			}
			// They are told to stay where they are now, at their own height: they may be on another floor than the plan.
			if (std::exchange(progress.noPath, false)) {
				const auto at = a_soldier.actor->GetPosition();
				progress.since = now;
				progress.place = a_soldier.at;
				progress.height = at.z;
				REX::INFO("{:08X} ordered to stay back at ({:.0f}, {:.0f}, {:.0f})", formID, at.x, at.y, at.z);
			}
			float nearest = Floor::RADIUS;
			if (a_fight.siege) {
				for (const auto& doorway : a_fight.siege->Doorways()) {
					nearest = std::min(nearest, Distance(progress.place, doorway.inside));
				}
			} else if (a_fight.flank) {
				nearest = Distance(progress.place, a_fight.flank->plan.target);
			}
			const float radius = std::clamp((nearest - OFF_DOORWAY) * Game::UNITS_PER_METER, LEAST, ROOM_TO_MOVE);
			auto        place = ToPoint(a_fight, progress.place);
			place.z = progress.height;
			orders[a_soldier.member.report.enemy] = { place, radius };
		}

		void Finish(const Progress& a_progress, RE::TESFormID a_formID) const
		{
			if (!a_progress.command.what.empty() && !a_progress.arrived) {
				REX::INFO("{:08X} never got there: {:.1f} m left after {:.1f} s", a_formID, a_progress.left, now - a_progress.since);
			}
		}

		static std::vector<Squad::Soldier> ToSquad(Fight& a_fight, const std::vector<Soldier>& a_soldiers)
		{
			std::vector<Squad::Soldier> squad;
			for (const auto& soldier : a_soldiers) {
				const float health = soldier.actor->GetActorValue(*RE::ActorValue::GetSingleton()->health);
				const auto [it, isNew] = a_fight.health.try_emplace(soldier.id, health);
				squad.push_back({ soldier.id, soldier.at, true, health < std::exchange(it->second, health) - 0.5f });
			}
			return squad;
		}

		static Point ToPoint(const Fight& a_fight, const Vec& a_place)
		{
			return { a_place.x * Game::UNITS_PER_METER, a_place.y * Game::UNITS_PER_METER, a_fight.floor->Height(a_place) * Game::UNITS_PER_METER };
		}

		const RE::TESObjectCELL&                          cell;
		float                                             now;
		std::vector<Squads::Suspicion>&                   suspicions;
		std::unordered_map<Awareness::Key, Orders::Area>& orders;

	public:
		std::vector<Vec> friends;
	};
}

void Squads::Set(const Settings& a_settings)
{
	settings = a_settings;
	if (!settings.AnyPlan()) {
		Clear();
		return;
	}
	for (auto& [key, fight] : fights) {
		if ((fight.siege && !settings.enabled) || (fight.flank && !settings.flank) || (fight.sweep && !settings.sweep) || (fight.retreat && !settings.retreat)) {
			Planner::End(fight, "this plan was switched off");
		}
		if (!settings.flank) {
			Drop(fight, fight.flankPlan);
		}
		if (!settings.sweep) {
			Drop(fight, fight.sweepPlan);
		}
		if (!settings.retreat) {
			Abandon(fight.retreatPlan);
		}
	}
}

void Squads::Alarm(const Point& a_place, float a_now)
{
	alarm = { a_place, a_now };
	fell.reset();
}

void Squads::Fell(const Point& a_place, float a_now)
{
	fell = { a_place, a_now };
}

bool Squads::IsRetreating()
{
	return std::ranges::any_of(fights, [](const auto& a_entry) { return a_entry.second.retreat && !a_entry.second.homeSince; });
}

std::vector<Awareness::Key> Squads::Checking()
{
	std::vector<Awareness::Key> groups;
	for (const auto& [group, fight] : fights) {
		if (fight.sweep || fight.sweepPlan.valid()) {
			groups.push_back(group);
		}
	}
	return groups;
}

void Squads::Clear()
{
	alarm.reset();
	fell.reset();
	for (auto& [key, fight] : fights) {
		Abandon(fight);
	}
	fights.clear();
	dead.places.clear();
	Orders::Set({});
}

std::vector<Squads::Suspicion> Squads::Update(RE::PlayerCharacter& a_player, const std::vector<Awareness::Member>& a_members, float a_now)
{
	static float nextThink{ 0.0f };

	std::vector<Suspicion> suspicions;
	if (!settings.AnyPlan() || (a_now < nextThink && nextThink <= a_now + THINK_SECONDS)) {
		return suspicions;
	}
	nextThink = a_now + THINK_SECONDS;

	// Outdoors the navmesh is spread over many cells, and there are few rooms.
	const auto cell = a_player.GetParentCell();
	if (!cell || !cell->IsInterior()) {
		Clear();
		return suspicions;
	}

	constexpr RE::TESFormID PERSON{ 0x013794 };  // ActorTypeNPC
	const auto              person = RE::TESForm::GetFormByID<RE::BGSKeyword>(PERSON);

	std::map<Awareness::Key, std::vector<Planner::Soldier>> groups;
	for (const auto& member : a_members) {
		RE::NiPointer<RE::Actor> actor{ RE::TESForm::GetFormByID<RE::Actor>(member.report.formID) };
		if (actor && !actor->IsDead(false) && Game::ToKey(actor->combatController) == member.report.enemy && actor->GetParentCell() == cell &&
			person && actor->HasKeyword(person)) {
			const auto at = ToMeters(Game::ToPoint(actor->GetPosition()));
			groups[member.report.group].push_back({ member, std::move(actor), static_cast<int>(member.report.formID), at });
		}
	}

	std::unordered_map<Awareness::Key, Orders::Area> orders;
	if (std::exchange(dead.cell, cell->GetFormID()) != cell->GetFormID()) {
		dead.places.clear();
	}
	Planner                                          planner{ *cell, a_now, suspicions, orders };
	for (const auto& [key, soldiers] : groups) {
		planner.friends.clear();
		for (const auto& soldier : soldiers) {
			planner.friends.push_back(soldier.at);
		}
		planner.Think(fights[key], soldiers);
	}
	for (auto& [key, fight] : fights) {
		if ((fight.siege || fight.flank || fight.sweep || fight.retreat) && !groups.contains(key)) {
			Planner::End(fight, "the fight is over");
		}
	}
	std::erase_if(fights, [&](auto& a_entry) {
		const bool old = a_now - a_entry.second.lastSeen > 10.0f || a_entry.second.lastSeen > a_now;
		if (old) {
			Abandon(a_entry.second);
		}
		return old;
	});
	std::erase_if(leftovers, [](const auto& a_isDone) { return a_isDone(); });
	Orders::Set(orders);
	const auto turned = Orders::TakeTurned();
	for (const auto& [key, soldiers] : groups) {
		for (const auto& soldier : soldiers) {
			if (std::ranges::contains(turned, soldier.member.report.enemy)) {
				REX::INFO("{:08X} breaks off the walk to its earlier place", soldier.member.report.formID);
			}
			const auto pressed = Orders::Press(soldier.actor->combatController);
			if (pressed == Orders::Pressed::kNothing) {
				continue;
			}
			REX::INFO("{:08X} had to be told directly: {}", soldier.member.report.formID, Orders::Describe(soldier.actor->combatController));
			auto& progress = fights[key].progress;
			if (const auto it = progress.find(soldier.id); it != progress.end() && pressed == Orders::Pressed::kOff) {
				it->second.noPath = a_now - it->second.since > 0.5f;  // sooner, the order before it was the problem
			}
		}
	}
	return suspicions;
}
