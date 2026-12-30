#include "Awareness.h"
#include "Flashlight.h"
#include "Game.h"
#include "GroupSearch.h"
#include "Orders.h"
#include "Search.h"
#include "Squads.h"

#include <GameThread.h>
#include <Startup.h>

// How 1.10.163 shares what enemies know, read from a disassembly of Fallout4.exe:
//   A combat group has one record per target. 0x1027800 updates it each time a member looks for the target. While any
//   member detected the target in the last fCombatDetectionKnownTimeLimit seconds, and the target is within
//   fCombatDetectionKnownDistanceLimit of that place, the record follows the target's real position.
//   Each enemy also has a small state of its own, which 0x108E730 fills from the group's record. Its "known" flag makes
//   the enemy use the target's real position. Without it, enemies read the last known position from the group's record,
//   through the few functions replaced below.
// This keeps a separate record per enemy, for the player only, clears the flag for an enemy that doesn't follow the
// player itself, and answers those reads from the enemy's own record.
namespace
{
	// MCM's own layout: shipped defaults, then what the player changed. Works without MCM.
	constexpr const char* DEFAULTS_FILE{ ".\\Data\\MCM\\Config\\EnemyAwareness\\settings.ini" };
	constexpr const char* SETTINGS_FILE{ ".\\Data\\MCM\\Settings\\EnemyAwareness.ini" };

	using Game::Field;
	using Game::ToGame;
	using Game::ToKey;
	using Game::ToPoint;
	using Game::UNITS_PER_METER;

	// Combat runs on several threads. The mutex is never held while calling the game.
	std::mutex       mutex;
	Awareness        awareness;
	Search           search;
	std::atomic_bool enabled{ false };
	std::atomic_bool showMarker{ false };

	Point PlayerPosition() { return ToPoint(RE::PlayerCharacter::GetSingleton()->GetPosition()); }

	// The parts of the game's combat classes this needs.
	struct Controller
	{
		static bool TargetsPlayer(void* a_controller)
		{
			const auto player = RE::PlayerCharacter::GetSingleton();
			if (!player) {
				return false;
			}
			if (const auto target = Field<RE::TESObjectREFR*>(a_controller, 0x180)) {
				return target == player;
			}
			const auto target = Field<RE::ObjectRefHandle>(a_controller, 0x6C).get();
			return target.get() == player;
		}
	};

	struct DetectionState
	{
		std::byte     pad00[0x34];
		RE::NiPoint3  eventPosition;  // 34
		std::byte     pad40[0xC];
		std::int16_t  levels[2];      // 4C - above 0: detected, exactly 0: only a noise or a shot
	};
	static_assert(offsetof(DetectionState, levels) == 0x4C);

	struct WorldLocation
	{
		RE::NiPoint3 position;  // 00
		void*        space;     // 10
	};
	static_assert(offsetof(WorldLocation, space) == 0x10);

	// A place near the noise, about as vague as the game makes it.
	Point NearNoise(const RE::NiPoint3& a_place)
	{
		thread_local std::minstd_rand         random{ std::random_device{}() };
		std::uniform_real_distribution<float> distance{ 96.0f, 192.0f };
		std::uniform_real_distribution<float> angle{ 0.0f, 6.2831853f };
		const float                           d = distance(random);
		const float                           a = angle(random);
		return { a_place.x + d * std::cos(a), a_place.y + d * std::sin(a), a_place.z };
	}

	void RecordLook(void* a_group, RE::Actor* a_enemy, const DetectionState& a_state)
	{
		const auto controller = a_enemy->combatController;
		if (!controller) {
			return;
		}
		const Awareness::Report report{ ToKey(controller), ToKey(a_group), a_enemy->GetFormID(), ToPoint(a_enemy->GetPosition()) };
		const auto              level = std::max(a_state.levels[0], a_state.levels[1]);
		const auto              player = PlayerPosition();
		const auto              noise = level == 0 ? std::optional{ NearNoise(a_state.eventPosition) } : std::nullopt;
		const float             now = RE::AITimer::fTimer();

		bool changed = false;
		bool following = false;
		{
			const std::scoped_lock lock{ mutex };
			changed = awareness.Look(report, level > 0, player, now);
			following = awareness.IsFollowing(report.enemy, player, now);
			if (noise) {
				awareness.Hear(report, *noise, now, ToPoint(a_state.eventPosition));
			}
		}
		if (changed) {
			REX::INFO("{:08X} {}", report.formID, following ? "detects the player" : "lost track of the player");
		}
	}

	// Sends a group that lost the player back to the last place it knew. The game marks such a place as searched and
	// never returns to it. Runs where the game itself adds these places.
	void KeepSearching(void* a_group, RE::Actor* a_player, const DetectionState& a_state)
	{
		{
			const bool             detected = std::max(a_state.levels[0], a_state.levels[1]) > 0;
			const std::scoped_lock lock{ mutex };
			if (!search.Look(ToKey(a_group), detected, RE::AITimer::fTimer())) {
				return;
			}
		}
		if (Field<std::uint32_t>(a_group, 0x98) == 0) {
			return;  // the group isn't searching
		}
		constexpr int LOST_TARGET{ 1 };  // how much the place matters: fCombatSearchLocationLostTargetScore

		using LastKnown = bool(void*, RE::Actor*, WorldLocation*, float);
		using Add = void(void*, RE::Actor*, const WorldLocation*, int, float, float);
		static const REL::Relocation<LastKnown*> lastKnown{ REL::ID(823056) };
		static const REL::Relocation<Add*>       add{ REL::ID(1190193) };

		WorldLocation place{};
		if (lastKnown(a_group, a_player, &place, std::numeric_limits<float>::max())) {
			add(a_group, a_player, &place, LOST_TARGET, 0.0f, std::numeric_limits<float>::lowest());  // standard radius, as of now
			REX::INFO("a group goes back to where it lost the player");
		}
	}

	// A member of a group looked for a target.
	struct UpdateTarget
	{
		static constexpr std::uint64_t TARGET{ 1122432 };

		static int Hook(void* a_group, RE::Actor* a_enemy, RE::Actor* a_target, DetectionState* a_state)
		{
			const bool player = a_group && a_enemy && a_state && a_target && a_target == RE::PlayerCharacter::GetSingleton();
			if (enabled && player) {
				RecordLook(a_group, a_enemy, *a_state);
			}
			const int result = original(a_group, a_enemy, a_target, a_state);
			if (player) {
				KeepSearching(a_group, a_target, *a_state);
			}
			return result;
		}

		static inline decltype(&Hook) original{ nullptr };
	};

	// The game copies what the group knows to one enemy.
	struct UpdateState
	{
		static constexpr std::uint64_t TARGET{ 1288739 };

		static void Hook(void* a_state, RE::Actor* a_target, DetectionState* a_detection)
		{
			original(a_state, a_target, a_detection);
			if (!enabled || !a_state || !a_target || a_target != RE::PlayerCharacter::GetSingleton()) {
				return;
			}
			const auto             key = ToKey(Field<void*>(a_state, 0x18));
			const auto             player = PlayerPosition();
			const std::scoped_lock lock{ mutex };
			if (awareness.Knows(key) && !awareness.IsFollowing(key, player, RE::AITimer::fTimer())) {
				Field<bool>(a_state, 0x20) = false;  // the group detects the target now
				Field<bool>(a_state, 0x22) = false;  // the target's real position is known
			}
		}

		static inline decltype(&Hook) original{ nullptr };
	};

	enum class Answer
	{
		kGame,     // the game's own answer is right
		kPlace,    // this place instead
		kUnknown,  // this enemy has no idea
	};

	struct Reply
	{
		Answer answer{ Answer::kGame };
		Point  place;
	};

	Reply Ask(void* a_controller, float a_maxAge, bool a_followAllies)
	{
		if (!enabled || !a_controller || !Controller::TargetsPlayer(a_controller)) {
			return {};
		}
		const auto  key = ToKey(a_controller);
		const auto  player = PlayerPosition();
		const float now = RE::AITimer::fTimer();

		const std::scoped_lock lock{ mutex };
		if (!awareness.Knows(key) || awareness.IsFollowing(key, player, now)) {
			return {};
		}
		if (const auto belief = awareness.BeliefOf(key)) {
			return now - belief->time < a_maxAge ? Reply{ Answer::kPlace, belief->position } : Reply{ Answer::kUnknown, {} };
		}
		if (const auto ally = a_followAllies ? awareness.AllyInTheKnow(key) : std::nullopt) {
			return { Answer::kPlace, *ally };
		}
		return { Answer::kUnknown, {} };
	}

	bool Apply(const Reply& a_reply, bool a_result, RE::NiPoint3& a_place)
	{
		if (a_reply.answer == Answer::kPlace) {
			a_place = ToGame(a_reply.place);
			return true;
		}
		return a_reply.answer == Answer::kGame && a_result;
	}

	// Where an enemy thinks its target is, for movement, cover and flanking. ID is one of two functions that do this.
	template <std::uint64_t ID>
	struct TargetPlace
	{
		static constexpr std::uint64_t TARGET{ ID };

		static bool Hook(void* a_state, RE::NiPoint3* a_place)
		{
			const bool result = original(a_state, a_place);
			return Apply(Ask(Field<void*>(a_state, 0x18), std::numeric_limits<float>::max(), true), result, *a_place);
		}

		static inline decltype(&Hook) original{ nullptr };
	};

	// The same for cover, fleeing and grenades. This one returns a pointer into the group's record, and the target's real
	// position if there is none.
	struct CoverPlace
	{
		static constexpr std::uint64_t TARGET{ 1215605 };

		static const RE::NiPoint3* Hook(void* a_state)
		{
			// Callers keep the pointer while they run, and can call this again meanwhile.
			thread_local std::array<RE::NiPoint3, 32> places;
			thread_local std::size_t                  next{ 0 };

			const auto result = original(a_state);
			const auto reply = Ask(Field<void*>(a_state, 0x18), std::numeric_limits<float>::max(), true);
			if (reply.answer != Answer::kPlace) {
				return result;  // callers need a place, so an enemy that has no idea and no ally to ask gets the group's
			}
			auto& place = places[next++ % places.size()];
			place = ToGame(reply.place);
			return &place;
		}

		static inline decltype(&Hook) original{ nullptr };
	};

	// Where an enemy aims while it can't see its target.
	template <std::uint64_t ID>
	struct AimPlace
	{
		static constexpr std::uint64_t TARGET{ ID };

		static bool Hook(void* a_aim, RE::NiPoint3* a_place)
		{
			constexpr float MAX_AGE{ 10.0f };  // fCombatAimLastKnownLocationTimeLimit

			const bool result = original(a_aim, a_place);
			return Apply(Ask(Field<void*>(a_aim, 0x10), MAX_AGE, false), result, *a_place);
		}

		static inline decltype(&Hook) original{ nullptr };
	};

	// Where an enemy walks to reach its target. If this fails, the game walks to the target's real position, so an enemy
	// without a clue stays where it is.
	struct GoalPlace
	{
		static constexpr std::uint64_t TARGET{ 823056 };

		static bool Hook(void* a_group, RE::Actor* a_target, WorldLocation* a_out, RE::Actor* a_enemy)
		{
			const bool result = original(a_group, a_target, a_out, std::numeric_limits<float>::max());
			if (!result || !a_enemy) {
				return result;
			}
			const auto reply = Ask(a_enemy->combatController, std::numeric_limits<float>::max(), true);
			if (reply.answer != Answer::kGame) {
				a_out->position = reply.answer == Answer::kPlace ? ToGame(reply.place) : a_enemy->GetPosition();
			}
			return true;
		}

		static inline bool (*original)(void*, RE::Actor*, WorldLocation*, float){ nullptr };
	};

	// One enemy noticed a body. The game's own answer, 0xD81CE0, is that they walk over, look at it and go back.
	struct Discovery
	{
		RE::TESFormID finder{ 0 };
		RE::TESFormID body{ 0 };
	};

	std::vector<Discovery> discoveries;  // under the mutex

	struct FindBody
	{
		static constexpr std::uint64_t TARGET{ 1314504 };

		static void Hook(RE::Actor* a_finder, RE::Actor* a_body)
		{
			original(a_finder, a_body);
			if (enabled && a_finder && a_body) {
				const std::scoped_lock lock{ mutex };
				discoveries.push_back({ a_finder->GetFormID(), a_body->GetFormID() });
			}
		}

		static inline decltype(&Hook) original{ nullptr };
	};

	struct Call
	{
		std::uint64_t  function;
		std::ptrdiff_t offset;

		std::uintptr_t Address() const { return REL::ID(function).address() + offset; }

		bool Reaches(std::uint64_t a_target) const
		{
			const auto   address = Address();
			std::int32_t distance = 0;
			std::memcpy(&distance, reinterpret_cast<const void*>(address + 1), sizeof(distance));
			if (*reinterpret_cast<const std::uint8_t*>(address) == 0xE8 && address + 5 + distance == REL::ID(a_target).address()) {
				return true;
			}
			REX::ERROR("the call at {:X} is not as expected; another plugin may have changed it", address);
			return false;
		}
	};

	constexpr std::array UPDATE_TARGET_CALLS{ Call{ 222126, 0x92 }, Call{ 1393452, 0x15A } };
	constexpr std::array UPDATE_STATE_CALLS{ Call{ 1122432, 0x958 }, Call{ 700576, 0x176 } };
	constexpr std::array PLACE_CALLS{
		Call{ 717230, 0x146 }, Call{ 32241, 0x140 }, Call{ 995661, 0x200 }, Call{ 749702, 0x726 }, Call{ 724660, 0x4F },
		Call{ 685822, 0xEB }, Call{ 1517376, 0x163 }, Call{ 211750, 0xE0 }, Call{ 1440212, 0x166 }, Call{ 1440212, 0x295 },
		Call{ 1278336, 0x136 }, Call{ 1192808, 0x1A5 }, Call{ 59894, 0xC2 }, Call{ 545722, 0x1E3 }, Call{ 6837, 0xDE },
		Call{ 959954, 0xCB }, Call{ 953932, 0x160 }, Call{ 366791, 0x1ED }, Call{ 630088, 0x2AC }, Call{ 477056, 0x12A }
	};
	constexpr std::array PLACE_OR_ATTACK_CALLS{ Call{ 1455979, 0x140 }, Call{ 1176860, 0x1DF }, Call{ 178752, 0x55 }, Call{ 159079, 0x14D } };
	constexpr std::array COVER_CALLS{
		Call{ 863618, 0x297 }, Call{ 411647, 0xB4 }, Call{ 577185, 0x11F }, Call{ 645799, 0x299 }, Call{ 912425, 0x162 },
		Call{ 146626, 0xC4 }, Call{ 1183140, 0x141 }, Call{ 450519, 0xE4 }, Call{ 648194, 0x11E }, Call{ 734190, 0x13E }
	};
	constexpr std::array AIM_CALLS{ Call{ 813963, 0x251 } };
	constexpr std::array AIM_START_CALLS{ Call{ 1034063, 0x2E } };
	constexpr std::array FIND_BODY_CALLS{ Call{ 198921, 0x471 } };
	constexpr std::array GOAL_CALLS{ Call{ 1172728, 0x6A } };

	constexpr std::uint64_t PLACE{ 1056276 };
	constexpr std::uint64_t PLACE_OR_ATTACK{ 897384 };
	constexpr std::uint64_t AIM{ 191948 };
	constexpr std::uint64_t AIM_START{ 1030702 };

	bool AllReach(std::span<const Call> a_calls, std::uint64_t a_target)
	{
		return std::ranges::all_of(a_calls, [&](const Call& a_call) { return a_call.Reaches(a_target); });
	}

	// The function that asks for the goal keeps the enemy in rsi: mov rcx, [rsi+328h] reads its combat controller.
	bool GoalKeepsEnemy()
	{
		constexpr std::array<std::uint8_t, 7> READS_ENEMY{ 0x48, 0x8B, 0x8E, 0x28, 0x03, 0x00, 0x00 };
		const auto                            address = REL::ID(GOAL_CALLS[0].function).address() + 0x47;
		return std::memcmp(reinterpret_cast<const void*>(address), READS_ENEMY.data(), READS_ENEMY.size()) == 0;
	}

	template <class H>
	void Install(std::span<const Call> a_calls)
	{
		H::original = reinterpret_cast<decltype(H::original)>(REL::ID(H::TARGET).address());
		for (const auto& call : a_calls) {
			REL::GetTrampoline().write_call<5>(call.Address(), H::Hook);
		}
	}

	void InstallGoal()
	{
		GoalPlace::original = reinterpret_cast<decltype(GoalPlace::original)>(REL::ID(GoalPlace::TARGET).address());

		// The call's fourth argument is a float, so r9 is free to carry the enemy:
		// mov r9, rsi; jmp [rip+0]; and then the address of the hook.
		std::array<std::uint8_t, 17> code{ 0x4C, 0x8B, 0xCE, 0xFF, 0x25, 0, 0, 0, 0 };
		const auto                   hook = reinterpret_cast<std::uintptr_t>(&GoalPlace::Hook);
		std::memcpy(code.data() + 9, &hook, sizeof(hook));

		auto&      trampoline = REL::GetTrampoline();
		const auto stub = trampoline.allocate(code.size());
		std::memcpy(stub, code.data(), code.size());
		trampoline.write_call<5>(GOAL_CALLS[0].Address(), reinterpret_cast<std::uintptr_t>(stub));
	}

	// All or nothing: with only some of these, enemies would act on two different ideas of where the player is.
	bool InstallAll()
	{
		if (!AllReach(UPDATE_TARGET_CALLS, UpdateTarget::TARGET) || !AllReach(UPDATE_STATE_CALLS, UpdateState::TARGET) ||
			!AllReach(PLACE_CALLS, PLACE) || !AllReach(PLACE_OR_ATTACK_CALLS, PLACE_OR_ATTACK) ||
			!AllReach(COVER_CALLS, CoverPlace::TARGET) || !AllReach(FIND_BODY_CALLS, FindBody::TARGET) || !AllReach(AIM_CALLS, AIM) ||
			!AllReach(AIM_START_CALLS, AIM_START) || !AllReach(GOAL_CALLS, GoalPlace::TARGET) || !GoalKeepsEnemy()) {
			return false;
		}
		Install<UpdateTarget>(UPDATE_TARGET_CALLS);
		Install<UpdateState>(UPDATE_STATE_CALLS);
		Install<TargetPlace<PLACE>>(PLACE_CALLS);
		Install<TargetPlace<PLACE_OR_ATTACK>>(PLACE_OR_ATTACK_CALLS);
		Install<CoverPlace>(COVER_CALLS);
		Install<AimPlace<AIM>>(AIM_CALLS);
		Install<AimPlace<AIM_START>>(AIM_START_CALLS);
		Install<FindBody>(FIND_BODY_CALLS);
		InstallGoal();
		return true;
	}

	// One of the game's number settings. Restore puts back what was there before the first Set.
	class GameLimit
	{
	public:
		explicit GameLimit(const char* a_name) :
			name(a_name)
		{}

		void Set(float a_value)
		{
			if (const auto setting = Find()) {
				if (!original) {
					original = setting->GetFloat();
				}
				setting->SetFloat(a_value);
			} else {
				REX::ERROR("the game setting {} is missing", name);
			}
		}

		void Restore()
		{
			if (const auto setting = original ? Find() : nullptr) {
				setting->SetFloat(*original);
			}
		}

	private:
		RE::Setting* Find() const
		{
			const auto collection = RE::GameSettingCollection::GetSingleton();
			const auto setting = collection ? collection->GetSetting(name) : nullptr;
			return setting && setting->GetType() == RE::Setting::SETTING_TYPE::kFloat ? setting : nullptr;
		}

		const char*          name;
		std::optional<float> original;
	};

	// The group's own record is left for what isn't replaced, such as the search. These limits keep it from following
	// the player longer than any single enemy does.
	GameLimit groupTrackTime{ "fCombatDetectionKnownTimeLimit" };
	GameLimit groupTrackDistance{ "fCombatDetectionKnownDistanceLimit" };

	// How enemies move. Works with separate awareness on or off. Main thread only.
	class Movement
	{
	public:
		// While two or more enemies fight the player, 0x123B8E0 scales down the offense of those outside the player's
		// view, by a number from their combat style: 0 for most raiders and Gunners. They then wait longer in cover,
		// attack for less time and throw no grenades. This is the least that is left of their offense.
		void SetOffscreenShare(std::optional<float> a_share)
		{
			offscreen = a_share;
			ApplyOffscreenShare();
		}

		// 0x123CB40 rejects new cover closer to the target than this. The game's 512 units rule out most of a room.
		void SetIndoorCoverDistance(std::optional<float> a_distance)
		{
			indoorCover = a_distance;
			Apply(coverDistance, indoors ? indoorCover : std::nullopt);
		}

		// How long a group looks for the player after losing them, and how closely. The game counts a place as searched
		// once an enemy sees it from 512 units, so a room gets a glance from its doorway. Indoors they now walk up to it.
		void SetSearch(std::optional<float> a_seconds)
		{
			searching = a_seconds.has_value();
			searchSeconds = a_seconds;
			ApplySearchTime();
			ApplyIndoorSearch();
		}

		void SetBodyDistance(std::optional<float> a_distance) { Apply(bodyDistance, a_distance); }

		// a_seekers: the groups that know about the player. a_everyone: so do all others, or can't be told apart.
		// a_checking: a squad is going through the rooms, and gets more time.
		// a_retreating: the last two cover each other on the way back, so none of them holds back fire.
		void Update(bool a_indoors, std::span<const Awareness::Key> a_seekers, bool a_everyone, bool a_checking, bool a_retreating)
		{
			if (std::exchange(retreating, a_retreating) != a_retreating) {
				ApplyOffscreenShare();
			}
			if (std::exchange(checking, a_checking) != a_checking) {
				ApplySearchTime();
			}
			// After a glimpse too short to count, 0x1031060 ends the search as if nobody had ever seen the player, about
			// 18 seconds later. The limit for that stays as it is for a group until somebody in it really has.
			const auto time = SearchTime();
			GroupSearch::Set(time ? a_seekers : std::span<const Awareness::Key>{}, time.value_or(0.0f));
			if (const auto wanted = a_everyone ? time : std::nullopt; std::exchange(glimpseSeconds, wanted) != wanted) {
				Apply(glimpseTime, wanted);
			}
			if (std::exchange(indoors, a_indoors) != a_indoors) {
				Apply(coverDistance, indoors ? indoorCover : std::nullopt);
				ApplyIndoorSearch();
			}
		}

	private:
		std::optional<float> SearchTime() const
		{
			constexpr float MORE_SECONDS{ 60.0f };
			return searchSeconds && checking ? std::optional{ *searchSeconds + MORE_SECONDS } : searchSeconds;
		}

		void ApplySearchTime()
		{
			constexpr float FORGET_SECONDS{ 60.0f };  // after that, if the game hasn't ended the search by itself

			const auto seconds = SearchTime();
			Apply(searchTime, seconds);
			Apply(forgetTime, seconds ? std::optional{ *seconds + FORGET_SECONDS } : std::nullopt);
			Apply(forgetFarTime, seconds ? std::optional{ *seconds + FORGET_SECONDS } : std::nullopt);
		}

		void ApplyOffscreenShare() { Apply(offscreenShare, offscreen && retreating ? std::optional{ 1.0f } : offscreen); }

		void ApplyIndoorSearch()
		{
			const bool close = indoors && searching;
			Apply(searchCheck, close ? std::optional{ 192.0f } : std::nullopt);
			Apply(searchApproach, close ? std::optional{ 128.0f } : std::nullopt);
			Apply(searchSight, close ? std::optional{ 512.0f } : std::nullopt);
		}

		static void Apply(GameLimit& a_limit, std::optional<float> a_value)
		{
			if (a_value) {
				a_limit.Set(*a_value);
			} else {
				a_limit.Restore();
			}
		}

		GameLimit            offscreenShare{ "fCombatGroupOffensiveMultMin" };
		GameLimit            coverDistance{ "fCombatCoverMinimumRange" };
		GameLimit            searchTime{ "fCombatStealthPointRegenLostDelayTime" };
		GameLimit            glimpseTime{ "fCombatStealthPointRegenAlertDelayTime" };
		GameLimit            forgetTime{ "fCombatDetectionLostRemoveTime" };
		GameLimit            forgetFarTime{ "fCombatDetectionLostRemoveDistanceTime" };
		GameLimit            searchCheck{ "fCombatSearchLocationCheckDistance" };
		GameLimit            searchApproach{ "fCombatSearchLocationLOSDistance" };
		GameLimit            searchSight{ "fCombatSearchSightRadius" };
		GameLimit            bodyDistance{ "fDeadReactionDistance" };
		std::optional<float> offscreen;
		std::optional<float> indoorCover;
		std::optional<float> searchSeconds;
		std::optional<float> glimpseSeconds;  // in force now
		bool                 searching{ false };
		bool                 indoors{ false };
		bool                 checking{ false };
		bool                 retreating{ false };
	};

	Movement movement;

	// A figure of light where enemies think the player is. Main thread only.
	class Marker
	{
	public:
		void Update(RE::PlayerCharacter& a_player, const std::optional<Point>& a_place)
		{
			// Not on top of the player.
			constexpr float MIN_DISTANCE{ 128.0f };

			const auto wanted = a_place && a_place->DistanceTo(ToPoint(a_player.GetPosition())) > MIN_DISTANCE ? a_place : std::nullopt;
			if (wanted != place) {
				Remove();
				if (wanted) {
					Place(a_player, *wanted);
				}
				place = wanted;
			}
			if (!dressed) {
				Dress();
			}
		}

		void Remove()
		{
			if (const auto ref = reference.get()) {
				ref->Disable();
				ref->SetDelete(true);
			}
			reference.reset();
			place.reset();
			dressed = true;
		}

	private:
		void Place(RE::PlayerCharacter& a_player, const Point& a_place)
		{
			constexpr std::string_view GAME_FILE{ "Fallout4.esm" };
			constexpr RE::TESFormID    MALE_FIGURE{ 0x036CD5 };
			constexpr RE::TESFormID    FEMALE_FIGURE{ 0x03B163 };

			const auto data = RE::TESDataHandler::GetSingleton();
			const auto cell = a_player.GetParentCell();
			const auto figure = data ? data->LookupForm<RE::BGSMovableStatic>(a_player.GetSex() == RE::SEX::kFemale ? FEMALE_FIGURE : MALE_FIGURE, GAME_FILE) : nullptr;
			if (!figure || !cell) {
				return;
			}
			RE::NEW_REFR_DATA request;
			request.location = ToGame(a_place);
			request.direction = { 0.0f, 0.0f, a_player.data.angle.z };
			request.object = figure;
			request.interior = cell->IsInterior() ? cell : nullptr;
			request.world = cell->IsInterior() ? nullptr : a_player.GetWorldSpace();
			reference = data->CreateReferenceAtLocation(request);
			if (const auto ref = reference.get()) {
				ref->SetTemporary();  // never written into a save
				dressed = false;
			}
		}

		// The model loads a moment after it is placed.
		void Dress()
		{
			const auto ref = reference.get();
			if (!ref) {
				dressed = true;
				return;
			}
			const auto model = ref->Get3D();
			if (!model) {
				return;
			}
			RE::bhkWorld::RemoveObjects(model, true, true);  // nobody bumps into it or shoots it
			if (const auto shader = LastingHologram()) {
				ref->ApplyEffectShader(shader);
			}
			dressed = true;
		}

		// The game's hologram effect fades out within 10 seconds, by raising its alpha test. This is a copy that doesn't.
		// It keeps the original's form ID and is never freed, because running effects point to it.
		static RE::TESEffectShader* LastingHologram()
		{
			constexpr RE::TESFormID HOLOGRAM{ 0x183AFB };

			alignas(RE::TESEffectShader) static std::array<std::byte, sizeof(RE::TESEffectShader)> memory;
			static RE::TESEffectShader*                                                            copy{ nullptr };
			if (!copy) {
				const auto original = RE::TESForm::GetFormByID<RE::TESEffectShader>(HOLOGRAM);
				if (!original) {
					return nullptr;
				}
				std::memcpy(memory.data(), static_cast<const void*>(original), memory.size());
				copy = reinterpret_cast<RE::TESEffectShader*>(memory.data());
				auto& data = copy->data;
				data.alphaTestStartValue = 0.0f;
				data.alphaTestEndValue = 0.0f;
				data.fillAlphaPersistentPercent = data.fillAlphaFullPercent;  // stay as bright as at the start
				data.edgeAlphaPersistentPercent = data.edgeAlphaFullPercent;
			}
			return copy;
		}

		RE::ObjectRefHandle  reference;
		std::optional<Point> place;
		bool                 dressed{ true };
	};

	Marker marker;

	// Says a combat line, the way the combat AI itself does. The game refuses a line that a group member said moments
	// ago, or that this voice doesn't have, so this tries a few. Returns the one it said, or nothing.
	const char* SayLine(RE::Actor& a_speaker)
	{
		struct Line
		{
			int         category;
			int         number;
			const char* name;
		};
		constexpr std::array LINES{
			Line{ 5, 0x42, "normal to combat" },
			Line{ 5, 0x45, "alert to combat" },
			Line{ 5, 0x49, "lost to combat" },
			Line{ 3, 0x22, "taunt" }
		};

		for (const auto& line : LINES) {
			if (Game::Say(a_speaker, line.category, line.number)) {
				return line.name;
			}
		}
		return nullptr;
	}

	// Calls those within earshot who aren't in the shouter's fight yet into it, the way the game does when one enemy
	// notices another in a fight. A noise can't do this: 0xDABB50 ignores noises made by allies and friends.
	void CallIn(RE::TESFormID a_shouter, float a_range)
	{
		using ShouldHelp = bool(RE::Actor*, RE::Actor*);                             // the helper and who needs help
		using StartCombat = bool(RE::AIProcess*, RE::Actor*, RE::Actor*, RE::Actor*);  // a helper needs no target
		static const REL::Relocation<ShouldHelp*>  shouldHelp{ REL::ID(435500) };
		static const REL::Relocation<StartCombat*> startCombat{ REL::ID(1514649) };

		const auto shouter = RE::TESForm::GetFormByID<RE::Actor>(a_shouter);
		const auto lists = RE::ProcessLists::GetSingleton();
		if (!shouter || shouter->IsDead(false) || !shouter->combatController || !lists) {
			return;
		}

		const auto                             place = ToPoint(shouter->GetPosition());
		std::vector<RE::NiPointer<RE::Actor>> nearby;
		for (const auto& handle : lists->highActorHandles) {
			auto actor = handle.get();
			if (actor && actor.get() != shouter && actor.get() != RE::PlayerCharacter::GetSingleton() && actor->currentProcess && !actor->IsDead(false) &&
				ToPoint(actor->GetPosition()).DistanceTo(place) <= a_range) {
				nearby.push_back(std::move(actor));
			}
		}

		for (const auto& actor : nearby) {
			if (actor->GetCombatGroup() == shouter->GetCombatGroup()) {
				continue;  // the game's check would say no as well
			}
			const float meters = ToPoint(actor->GetPosition()).DistanceTo(place) / UNITS_PER_METER;
			if (!shouldHelp(actor.get(), shouter)) {
				REX::INFO("  {:08X}, {:.0f} m from {:08X}, hears it but has no reason to help", actor->GetFormID(), meters, a_shouter);
			} else if (startCombat(actor->currentProcess, actor.get(), nullptr, shouter)) {
				REX::INFO("  {:08X}, {:.0f} m from {:08X}, hears it and joins the fight", actor->GetFormID(), meters, a_shouter);
			} else {
				REX::INFO("  {:08X}, {:.0f} m from {:08X}, hears it but the game kept it out of the fight", actor->GetFormID(), meters, a_shouter);
			}
		}
	}

	// The quiet kill: whoever sees the body of a friend raises the alarm. The others learn that something is wrong and
	// where the body is, and nothing about the player. A friend in the next room hears someone fall and comes to look.
	// Main thread only.
	class Bodies
	{
	public:
		static constexpr float SIGHT{ 12.0f };  // meters. The game's own 5.7 m is a body at their feet

		std::atomic_bool alarm{ true };

		void Clear()
		{
			alive.clear();
			fallen.clear();
			caller.reset();
			raised.reset();
		}

		// Whether they are still looking around after an alarm.
		bool IsActive(float a_now, float a_seconds) const { return raised && a_now >= *raised && a_now - *raised <= a_seconds; }

		// a_beliefs: what everyone in a fight knows about the player.
		void Update(RE::PlayerCharacter& a_player, const std::vector<std::pair<std::uint32_t, Awareness::Belief>>& a_beliefs, float a_shoutRange, float a_now)
		{
			constexpr float LOOK_SECONDS{ 1.0f };

			std::vector<Discovery> found;
			{
				const std::scoped_lock lock{ mutex };
				found.swap(discoveries);
			}
			if (!alarm) {
				Clear();  // whoever dies meanwhile is old news afterwards
				return;
			}
			for (const auto& [finder, body] : found) {
				Raise(a_player, finder, body, a_now, false);
			}
			Call(a_shoutRange, a_now);
			// Bodies that were there from the start are part of the place.
			if (a_now >= nextLook || nextLook > a_now + LOOK_SECONDS) {
				nextLook = a_now + LOOK_SECONDS;
				if (const auto lists = RE::ProcessLists::GetSingleton()) {
					for (const auto& handle : lists->highActorHandles) {
						if (const auto actor = handle.get(); actor && !actor->IsDead(false)) {
							alive.insert(actor->GetFormID());
						}
					}
				}
				Falls(a_player, a_now);
				Searchers(a_player, a_beliefs, a_now);
			}
		}

	private:
		struct Fall
		{
			float time{ 0.0f };
			bool  heard{ false };  // or too late for that
		};

		struct Caller
		{
			RE::TESFormID finder{ 0 };
			float         time{ 0.0f };
		};

		// Somebody who died without a fight makes one noise, as they fall. It reaches 11 m through walls.
		void Falls(RE::PlayerCharacter& a_player, float a_now)
		{
			constexpr std::int32_t LOUDNESS{ 75 };   // like a suppressed gun
			constexpr float        AFTER{ 2.0f };    // the player has one noise at a time, and the shot itself lasts this long

			std::erase_if(fallen, [](const auto& a_entry) {  // some get up again, like ghouls near a glowing one
				const auto actor = RE::TESForm::GetFormByID<RE::Actor>(a_entry.first);
				return !actor || !actor->IsDead(false);
			});
			for (const auto formID : alive) {
				if (const auto actor = RE::TESForm::GetFormByID<RE::Actor>(formID); actor && actor->IsDead(false)) {
					fallen.try_emplace(formID, Fall{ a_now });
				}
			}
			for (auto& [formID, fall] : fallen) {
				if (fall.heard || a_now - fall.time < AFTER) {
					continue;
				}
				fall.heard = true;
				const auto body = RE::TESForm::GetFormByID<RE::Actor>(formID);
				const auto process = a_player.currentProcess;
				if (!body || !process || IsSomeoneElses(a_player, *body)) {
					continue;
				}
				float nearest = std::numeric_limits<float>::max();  // friend, in game units
				bool  isFight = false;
				for (const auto& handle : RE::ProcessLists::GetSingleton()->highActorHandles) {
					const auto actor = handle.get();
					if (actor && actor.get() != &a_player && !actor->IsDead(false) && actor->GetHostileToActor(&a_player)) {
						isFight |= actor->combatController != nullptr;
						if (Game::AreFriends(*actor, *body)) {
							nearest = std::min(nearest, ToPoint(body->GetPosition()).DistanceTo(ToPoint(actor->GetPosition())));
						}
					}
				}
				if (nearest < std::numeric_limits<float>::max() && !isFight) {
					REX::INFO("{:08X} fell, heard up to about 11 m away, the nearest friend is {:.1f} m away", formID, nearest / UNITS_PER_METER);
					process->SetActorsDetectionEvent(&a_player, body->GetPosition(), LOUDNESS, &a_player);
					Squads::Fell(ToPoint(body->GetPosition()), a_now);
				}
			}
		}

		// The game's own answer to a body is only for those who aren't in a fight. Someone who came to look for the cause
		// of a noise is, to the game, but doesn't know about the player yet.
		void Searchers(RE::PlayerCharacter& a_player, const std::vector<std::pair<std::uint32_t, Awareness::Belief>>& a_beliefs, float a_now)
		{
			constexpr float CLOSE{ 5.0f };  // meters. Small, because a wall may be in between

			const auto IsUnaware = [](const auto& a_entry) {
				return a_entry.second.source == Awareness::Source::kNone || a_entry.second.source == Awareness::Source::kNoise;
			};
			if (fallen.empty() || !std::ranges::all_of(a_beliefs, IsUnaware)) {
				return;
			}
			for (const auto& [finder, belief] : a_beliefs) {
				const auto actor = RE::TESForm::GetFormByID<RE::Actor>(finder);
				if (!actor || !actor->combatController) {
					continue;
				}
				for (const auto& [formID, fall] : fallen) {
					const auto body = RE::TESForm::GetFormByID<RE::Actor>(formID);
					if (body && ToPoint(body->GetPosition()).DistanceTo(ToPoint(actor->GetPosition())) <= CLOSE * UNITS_PER_METER &&
						Game::AreFriends(*actor, *body) && !IsSomeoneElses(a_player, *body)) {
						Raise(a_player, finder, formID, a_now, true);
						return;  // the bodies have changed
					}
				}
			}
		}

		// The finder calls those in earshot, as soon as the game has them in a fight themselves.
		void Call(float a_range, float a_now)
		{
			constexpr float LIMIT{ 5.0f };  // seconds

			if (!caller) {
				return;
			}
			const auto finder = RE::TESForm::GetFormByID<RE::Actor>(caller->finder);
			if (!finder || finder->IsDead(false) || a_now - caller->time > LIMIT || a_now < caller->time) {
				caller.reset();
			} else if (finder->combatController) {
				GameThread::AddTask("call in", [formID = caller->finder, a_range]() { CallIn(formID, a_range); });
				caller.reset();
			}
		}

		// If somebody else they fight did it, the player has nothing to do with it.
		static bool IsSomeoneElses(RE::PlayerCharacter& a_player, RE::Actor& a_body)
		{
			const auto killer = a_body.myKiller.get();
			return killer && killer.get() != &a_player && killer->GetHostileToActor(&a_player);
		}

		void Raise(RE::PlayerCharacter& a_player, RE::TESFormID a_finder, RE::TESFormID a_body, float a_now, bool a_searching)
		{
			constexpr std::int32_t LOUDNESS{ 100 };  // like a gunshot

			const auto finder = RE::TESForm::GetFormByID<RE::Actor>(a_finder);
			const auto body = RE::TESForm::GetFormByID<RE::Actor>(a_body);
			const auto process = a_player.currentProcess;
			if (!finder || !body || !process || finder->IsDead(false) || (finder->combatController && !a_searching) || !finder->GetHostileToActor(&a_player)) {
				return;
			}
			if (!Game::AreFriends(*finder, *body)) {
				REX::INFO("{:08X} finds the body of {:08X}, no friend of theirs", a_finder, a_body);
				return;
			}
			if (IsSomeoneElses(a_player, *body)) {
				REX::INFO("{:08X} finds the body of {:08X}, killed by somebody else", a_finder, a_body);
				return;
			}
			if (alive.erase(a_body) == 0) {
				REX::INFO("{:08X} finds the body of {:08X}, which is old news", a_finder, a_body);
				return;
			}
			fallen.erase(a_body);
			caller = { a_finder, a_now };
			const auto line = SayLine(*finder);
			const auto place = body->GetPosition();
			raised = a_now;
			REX::INFO("{:08X} finds the body of {:08X} at ({:.0f}, {:.0f}) and raises the alarm ({})", a_finder, a_body, place.x, place.y,
				line ? line : "no voice line");
			// To the game this is a noise the player made at the body, so everyone near turns to that place.
			process->SetActorsDetectionEvent(&a_player, place, LOUDNESS, &a_player);
			Squads::Alarm(ToPoint(place), a_now);
		}

		std::unordered_set<RE::TESFormID> alive;  // seen alive since the player came here
		std::unordered_map<RE::TESFormID, Fall> fallen;  // bodies nobody has found yet
		std::optional<Caller>             caller;
		std::optional<float>              raised;
		float                             nextLook{ 0.0f };
	};

	Bodies bodies;

	void DoShouts(const std::vector<Awareness::Shout>& a_shouts, float a_now)
	{
		for (const auto& shout : a_shouts) {
			const auto speaker = RE::TESForm::GetFormByID<RE::Actor>(shout.formID);
			const bool alive = speaker && !speaker->IsDead(false);
			if (!alive || !speaker->combatController || ToKey(speaker->combatController) != shout.enemy) {
				{
					const std::scoped_lock lock{ mutex };
					awareness.Forget(shout.enemy);
				}
				REX::INFO("{:08X} never got to shout: {}", shout.formID, alive ? "it left the fight" : "dead");
				continue;
			}

			const auto line = SayLine(*speaker);
			std::size_t told = 0;
			float       range = 0.0f;
			{
				const std::scoped_lock lock{ mutex };
				told = awareness.Tell(shout.enemy, a_now).size();
				range = awareness.settings.shoutRange;
			}
			REX::INFO("{:08X} shouts ({}), {} learn where the player is", shout.formID, line ? line : "no voice line", told);
			// Later on the main thread, where the game itself starts fights, instead of during the player's update.
			GameThread::AddTask("call in", [shouter = shout.formID, range]() { CallIn(shouter, range); });
		}
	}

	void LogBeliefs(const std::vector<std::pair<std::uint32_t, Awareness::Belief>>& a_beliefs, const Point& a_player, float a_now)
	{
		constexpr std::array SOURCES{ "no idea", "seen", "noise", "told", "guess" };
		for (const auto& [formID, belief] : a_beliefs) {
			const auto source = SOURCES[static_cast<std::size_t>(belief.source)];
			if (belief.source == Awareness::Source::kNone) {
				REX::INFO("  {:08X}: {}", formID, source);
			} else {
				REX::INFO("  {:08X}: {} {:.1f} s ago, {:.1f} m from the real place", formID, source, a_now - belief.time,
					belief.position.DistanceTo(a_player) / UNITS_PER_METER);
			}
		}
	}

	void Tick(RE::PlayerCharacter& a_player)
	{
		constexpr float LOG_SECONDS{ 5.0f };
		static float    nextLog{ 0.0f };

		if (!enabled) {
			marker.Remove();
			Squads::Clear();
			bodies.Clear();
			return;
		}
		const float now = RE::AITimer::fTimer();
		const auto  position = ToPoint(a_player.GetPosition());
		const bool  log = now >= nextLog || nextLog > now + LOG_SECONDS;

		// Places from before a door or a trip mean nothing on the other side.
		static const void* lastSpace{ nullptr };
		const auto         cell = a_player.GetParentCell();
		const void* const  space = cell && cell->IsInterior() ? static_cast<const void*>(cell) : a_player.GetWorldSpace();
		const bool         moved = std::exchange(lastSpace, space) != space;

		std::vector<Awareness::Shout>                            shouts;
		std::optional<Point>                                     lastSeen;
		std::vector<std::pair<std::uint32_t, Awareness::Belief>> beliefs;
		std::vector<Awareness::Member>                           members;
		float                                                    shoutRange = 0.0f;
		{
			const std::scoped_lock lock{ mutex };
			if (moved) {
				awareness.Clear();
			}
			awareness.ForgetIdle(now);
			shouts = awareness.TakeShouts(now);
			lastSeen = awareness.LastSeen(position, now);
			beliefs = awareness.All();
			shoutRange = awareness.settings.shoutRange;
			members = awareness.Members();
		}
		if (moved) {
			Squads::Clear();
			bodies.Clear();
		}
		bodies.Update(a_player, beliefs, shoutRange, now);
		if (log) {
			nextLog = now + LOG_SECONDS;
			LogBeliefs(beliefs, position, now);
		}
		DoShouts(shouts, now);
		if (const auto suspicions = Squads::Update(a_player, members, now); !suspicions.empty()) {
			const std::scoped_lock lock{ mutex };
			for (const auto& [enemy, place] : suspicions) {
				awareness.Suspect(enemy, place);
			}
		}
		marker.Update(a_player, showMarker ? lastSeen : std::nullopt);
	}

	// Runs on the main thread each frame the game isn't paused.
	struct PlayerUpdate
	{
		static void Hook(RE::PlayerCharacter* a_player, float a_delta)
		{
			GameThread::Check("player update");
			original(a_player, a_delta);
			const auto cell = a_player->GetParentCell();
			const auto now = RE::AITimer::fTimer();
			auto       seekers = Squads::Checking();
			const bool isChecking = !seekers.empty();
			bool       everyone = false;  // a body raises the alarm for all who are near
			{
				const std::scoped_lock lock{ mutex };
				everyone = bodies.IsActive(now, search.seconds);
				if (enabled && GroupSearch::isInstalled) {
					seekers = awareness.GroupsInTheKnow(now, search.seconds, std::move(seekers));
				} else {
					everyone |= isChecking || search.IsActive(now);
				}
			}
			movement.Update(cell && cell->IsInterior(), seekers, everyone, isChecking, Squads::IsRetreating());
			Tick(*a_player);
			Flashlight::Update(*a_player, RE::AITimer::fTimer());
		}

		static inline REL::Relocation<decltype(&Hook)> original;
	};

	float ReadNumber(const char* a_name, float a_default, float a_min, float a_max)
	{
		float value = a_default;
		for (const auto file : { DEFAULTS_FILE, SETTINGS_FILE }) {
			std::array<char, 32> text{};
			REX::W32::GetPrivateProfileStringA("Awareness", a_name, "", text.data(), static_cast<std::uint32_t>(text.size()), file);
			const auto end = text.data() + std::strlen(text.data());
			if (end == text.data()) {
				continue;
			}
			float      number = 0.0f;
			const auto result = std::from_chars(text.data(), end, number);
			if (result.ec == std::errc{} && result.ptr == end && number >= a_min && number <= a_max) {
				value = number;
			} else {
				REX::WARN("{} must be a number from {} to {}, so {} is used", a_name, a_min, a_max, value);
			}
		}
		return value;
	}

	void LoadSettings()
	{
		Awareness::Settings read;
		read.trackSeconds = ReadNumber("fTrackSeconds", read.trackSeconds, 0.0f, 60.0f);
		read.trackDistance = ReadNumber("fTrackMeters", read.trackDistance / UNITS_PER_METER, 0.0f, 100.0f) * UNITS_PER_METER;
		read.shoutDelay = ReadNumber("fShoutDelay", read.shoutDelay, 0.0f, 60.0f);
		read.shoutRepeat = ReadNumber("fShoutRepeat", read.shoutRepeat, 1.0f, 60.0f);
		read.shoutRange = ReadNumber("fShoutMeters", read.shoutRange / UNITS_PER_METER, 0.0f, 1000.0f) * UNITS_PER_METER;
		const bool on = ReadNumber("bEnabled", 1.0f, 0.0f, 1.0f) != 0.0f;
		showMarker = ReadNumber("bShowLastSeen", 1.0f, 0.0f, 1.0f) != 0.0f;

		{
			const std::scoped_lock lock{ mutex };
			awareness.settings = read;
			if (!on) {
				awareness.Clear();
			}
		}
		if (on) {
			groupTrackTime.Set(read.trackSeconds);
			groupTrackDistance.Set(read.trackDistance);
		} else {
			groupTrackTime.Restore();
			groupTrackDistance.Restore();
		}
		enabled = on;
		REX::INFO("{}: follow {} s and {:.1f} m, shout after {} s and every {} s, heard {:.0f} m, marker {}", on ? "on" : "off", read.trackSeconds,
			read.trackDistance / UNITS_PER_METER, read.shoutDelay, read.shoutRepeat, read.shoutRange / UNITS_PER_METER, showMarker.load());

		const bool  offscreen = ReadNumber("bOffscreenOffense", 1.0f, 0.0f, 1.0f) != 0.0f;
		const float share = ReadNumber("fOffscreenOffense", 50.0f, 0.0f, 100.0f);
		const bool  closeCover = ReadNumber("bCloseCover", 1.0f, 0.0f, 1.0f) != 0.0f;
		const float coverMeters = ReadNumber("fCloseCoverMeters", 3.5f, 0.0f, 7.5f);
		movement.SetOffscreenShare(offscreen ? std::optional{ share / 100.0f } : std::nullopt);
		movement.SetIndoorCoverDistance(closeCover ? std::optional{ coverMeters * UNITS_PER_METER } : std::nullopt);
		const bool  longSearch = ReadNumber("bLongSearch", 1.0f, 0.0f, 1.0f) != 0.0f;
		const float searchSeconds = ReadNumber("fSearchSeconds", 90.0f, 30.0f, 600.0f);
		movement.SetSearch(longSearch ? std::optional{ searchSeconds } : std::nullopt);
		{
			const std::scoped_lock lock{ mutex };
			search.seconds = longSearch ? searchSeconds : 0.0f;
		}
		const bool  squads = ReadNumber("bCoverDoorways", 1.0f, 0.0f, 1.0f) != 0.0f;
		const float squadShare = ReadNumber("fCoverDoorwaysPercent", 100.0f, 0.0f, 100.0f);
		const bool  flank = ReadNumber("bPinAndFlank", 1.0f, 0.0f, 1.0f) != 0.0f;
		const float flankShare = ReadNumber("fPinAndFlankPercent", 100.0f, 0.0f, 100.0f);
		const bool  bodyAlarm = ReadNumber("bBodyAlarm", 1.0f, 0.0f, 1.0f) != 0.0f;
		bodies.alarm = bodyAlarm;
		movement.SetBodyDistance(on && bodyAlarm ? std::optional{ Bodies::SIGHT * UNITS_PER_METER } : std::nullopt);
		REX::INFO("raise the alarm over a friend's body: {}, from {} m", bodyAlarm, Bodies::SIGHT);
		Flashlight::Set({ ReadNumber("bFlashlightBright", 1.0f, 0.0f, 1.0f) != 0.0f, ReadNumber("bFlashlightNoticed", 1.0f, 0.0f, 1.0f) != 0.0f });
		const bool  trial = ReadNumber("bTrial", 0.0f, 0.0f, 1.0f) != 0.0f;
		const bool  retreat = ReadNumber("bRetreat", 1.0f, 0.0f, 1.0f) != 0.0f;
		const float retreatShare = ReadNumber("fRetreatPercent", 100.0f, 0.0f, 100.0f);
		REX::INFO("the last two go back to friends: {}, in {}% of fights", retreat, retreatShare);
		const bool  fallBack = ReadNumber("bFallBack", 1.0f, 0.0f, 1.0f) != 0.0f;
		const float fallBackShare = ReadNumber("fFallBackPercent", 100.0f, 0.0f, 100.0f);
		REX::INFO("fall back from a room the player rushes into: {}, in {}% of fights", fallBack, fallBackShare);
		const bool  sweep = ReadNumber("bSearchInPairs", 1.0f, 0.0f, 1.0f) != 0.0f;
		const float sweepShare = ReadNumber("fSearchInPairsPercent", 100.0f, 0.0f, 100.0f);
		Squads::Set({ squads, squadShare / 100.0f, flank, flankShare / 100.0f, sweep, sweepShare / 100.0f, fallBack, fallBackShare / 100.0f, retreat, retreatShare / 100.0f, trial });
		REX::INFO("check the rooms in pairs once the player is gone: {}, {}% of the time", sweep, sweepShare);
		REX::INFO("pin the place the player shot from and go around to it: {}, {}% of the time", flank, flankShare);
		REX::INFO("cover the doorways of the player's room and go in together: {}, in {}% of fights", squads, squadShare);
		REX::INFO("search for {} s and closely indoors: {}", searchSeconds, longSearch);
		REX::INFO("off-screen enemies keep at least {}% of their offense: {}, cover indoors from {:.1f} m: {}", share, offscreen, coverMeters, closeCover);
	}

	// MCM opens from the pause menu and saves each change right away.
	class MenuSink : public RE::BSTEventSink<RE::MenuOpenCloseEvent>
	{
		RE::BSEventNotifyControl ProcessEvent(const RE::MenuOpenCloseEvent& a_event, RE::BSTEventSource<RE::MenuOpenCloseEvent>*) override
		{
			if (!a_event.opening && a_event.menuName == std::string_view{ "PauseMenu" }) {
				LoadSettings();
			}
			return RE::BSEventNotifyControl::kContinue;
		}
	};

	void Start()
	{
		LoadSettings();
		static MenuSink menuSink;
		if (const auto ui = RE::UI::GetSingleton()) {
			ui->RegisterSink(&menuSink);
		}
		REL::Relocation<std::uintptr_t> vtable{ RE::PlayerCharacter::VTABLE[0] };
		Orders::Install();
		GroupSearch::Install();
		Flashlight::Install();
		PlayerUpdate::original = vtable.write_vfunc(0xCF, PlayerUpdate::Hook);
	}

	void OnMessage(F4SE::MessagingInterface::Message* a_message)
	{
		switch (a_message->type) {
		case F4SE::MessagingInterface::kGameDataReady:
			if (static bool started = false; a_message->data && !std::exchange(started, true)) {
				Start();
			}
			break;
		case F4SE::MessagingInterface::kPreLoadGame:
			{
				marker.Remove();
				GroupSearch::Set({}, 0.0f);
				Squads::Clear();
				bodies.Clear();
				const std::scoped_lock lock{ mutex };
				awareness.Clear();
				search.Clear();
				discoveries.clear();
			}
			break;
		default:
			break;
		}
	}
}

// F4SE 0.6.23 loads a plugin only if it exports F4SEPlugin_Query as well as F4SEPlugin_Load.
F4SE_PLUGIN_QUERY(const F4SE::QueryInterface* a_f4se, F4SE::PluginInfo* a_info)
{
	a_info->infoVersion = F4SE::PluginInfo::kVersion;
	a_info->name = "EnemyAwareness";
	a_info->version = 49;
	return !a_f4se->IsEditor() && a_f4se->RuntimeVersion() == F4SE::RUNTIME_1_10_163;
}

F4SE_PLUGIN_LOAD(const F4SE::LoadInterface* a_f4se)
{
	if (a_f4se->IsEditor() || a_f4se->RuntimeVersion() != F4SE::RUNTIME_1_10_163) {
		return false;
	}
	Startup::Init(a_f4se, { .trampoline = true, .trampolineSize = 512 });
	if (!InstallAll()) {
		REX::ERROR("this Fallout4.exe is not laid out as expected, or another plugin changed it, so nothing was changed");
		return true;
	}

	// Returning false would unload the DLL while the game still calls its hooks.
	F4SE::GetMessagingInterface()->RegisterListener(OnMessage);
	return true;
}
