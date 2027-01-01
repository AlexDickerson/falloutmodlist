#include "Orders.h"

#include "Game.h"

// Read from a disassembly of Fallout4.exe 1.10.163: each combat controller has an area at +F8. The common kind,
// CombatAreaStandard, is a sphere around the enemy that reaches past its target, at least 4096 units wide, and its
// update (0xFFC1A0) corrects it every half second. The movement node "Return to Combat Area" (0x116EB40) walks an enemy
// that is outside its area to the middle, until it is inside. The searches for cover, attack places and places to
// search stay inside the area too.
namespace
{
	struct Taken
	{
		Orders::Area area;
		bool         taken{ false };    // the latest order
		bool         changed{ false };  // the area, by this or an earlier order
		// When the order ended. The game corrects an area only in some states, so the tiny one is widened first.
		std::optional<float> ended;
		float                since{ 0.0f };  // when the latest order was given
		float                pressed{ -1.0f };  // when the area was last switched on
	};

	// Combat runs on several threads. Never held while calling the game.
	std::mutex                                mutex;
	std::unordered_map<Awareness::Key, Taken> orders;
	std::vector<Awareness::Key>               turned;
	// Where each enemy last set off for on an order. Kept when the order ends, because the walk goes on.
	std::unordered_map<Awareness::Key, RE::NiPoint3> walks;

	// For the log: when the path of each enemy's walk changed its state. 1 to 4 are under way, 6 is a failure.
	struct PathState
	{
		float        time{ 0.0f };
		std::int32_t state{ 0 };
	};
	constexpr std::int32_t                                     NEW_WALK{ -1 }, NEW_COVERED_WALK{ -2 };
	std::unordered_map<Awareness::Key, std::vector<PathState>> paths;

	constexpr float USUAL_RADIUS{ 4096.0f };  // fCombatAreaStandardMinimumRadius
	constexpr float KEEP_ENDED{ 10.0f };      // seconds, for enemies whose area is updated late

	struct UpdateArea
	{
		static constexpr std::uint64_t  VTABLE{ 830101 };
		static constexpr std::size_t    SLOT{ 12 };
		static constexpr std::ptrdiff_t CONTROLLER{ 0x10 };
		static constexpr std::ptrdiff_t UPDATED{ 0x20 };
		static constexpr std::ptrdiff_t INTERVAL{ 0x24 };
		static constexpr std::ptrdiff_t SHAPE{ 0x30 };
		static constexpr std::ptrdiff_t SPACE{ 0xD0 };  // the cell or worldspace, empty before the game's first update

		struct Shape
		{
			std::byte    pad00[4];
			RE::NiPoint3 center;  // 04
			float        radius;  // 10
			std::byte    pad14[0xA0 - 0x14];
		};
		static_assert(offsetof(Shape, radius) == 0x10 && sizeof(Shape) == 0xA0);

		static void Hook(void* a_area)
		{
			const auto                  key = Game::ToKey(Game::Field<void*>(a_area, CONTROLLER));
			std::optional<Orders::Area> wanted;
			bool                        ended = false;
			if (Game::Field<void*>(a_area, SPACE)) {
				const std::scoped_lock lock{ mutex };
				if (const auto it = orders.find(key); it != orders.end()) {
					it->second.taken = it->second.changed = true;
					wanted = it->second.area;
					if (it->second.ended) {
						ended = true;
						wanted->radius = USUAL_RADIUS;
						orders.erase(it);
					}
				}
			}
			if (!wanted) {
				original(a_area);
				return;
			}
			const auto  center = Game::ToGame(wanted->place);
			const auto& now = Game::Field<Shape>(a_area, SHAPE);
			if (now.radius != wanted->radius || now.center.x != center.x || now.center.y != center.y || now.center.z != center.z) {
				// The game's own setter tells the parts of the AI that depend on the area.
				using SetShape = void(void*, const Shape*);
				static const REL::Relocation<SetShape*> setShape{ REL::ID(730697) };

				alignas(16) Shape shape = now;
				shape.center = center;
				shape.radius = wanted->radius;
				setShape(a_area, &shape);
			}
			if (ended) {
				original(a_area);
				return;
			}
			Game::Field<float>(a_area, UPDATED) = RE::AITimer::fTimer();
			Game::Field<float>(a_area, INTERVAL) = 0.25f;
		}

		static inline REL::Relocation<decltype(&Hook)> original;
	};

	// "Return to Combat Area" picks its goal when it starts and walks there to the end, also when the area has moved. Then
	// the enemy ran to its old place first. So the walk is ended when the order changes, the way the node ends itself, and
	// the AI starts a new one. The node holds the path at +0 and the area at +8.
	struct Walk
	{
		// Jumps at the end of two small functions.
		static constexpr std::uint64_t  START_FROM{ 1307871 }, START{ 52020 };
		static constexpr std::ptrdiff_t START_JUMP{ 0x44 };
		static constexpr std::uint64_t  UPDATE_FROM{ 603737 }, UPDATE{ 1233970 };
		static constexpr std::ptrdiff_t UPDATE_JUMP{ 0x9 };

		static bool Reaches(std::uint64_t a_from, std::ptrdiff_t a_offset, std::uint64_t a_target, std::uint8_t a_instruction = 0xE9)
		{
			const auto   address = REL::ID(a_from).address() + a_offset;
			std::int32_t distance = 0;
			std::memcpy(&distance, reinterpret_cast<const void*>(address + 1), sizeof(distance));
			return *reinterpret_cast<const std::uint8_t*>(address) == a_instruction && address + 5 + distance == REL::ID(a_target).address();
		}

		static void Install()
		{
			if (!Reaches(START_FROM, START_JUMP, START) || !Reaches(UPDATE_FROM, UPDATE_JUMP, UPDATE)) {
				REX::WARN("the walk to the combat area is not as expected, so new orders don't interrupt an old walk");
				return;
			}
			start = REL::ID(START).address();
			update = REL::ID(UPDATE).address();
			auto& trampoline = REL::GetTrampoline();
			trampoline.write_jmp<5>(REL::ID(START_FROM).address() + START_JUMP, OnStart);
			trampoline.write_jmp<5>(REL::ID(UPDATE_FROM).address() + UPDATE_JUMP, OnUpdate);
		}

		static void* AreaOf(void** a_node)
		{
			const auto area = a_node[0] ? a_node[1] : nullptr;
			return area && Game::Field<std::uintptr_t>(area, 0) == REL::ID(UpdateArea::VTABLE).address() ? area : nullptr;
		}

		// Call it with the lock.
		static void Note(Awareness::Key a_key, std::int32_t a_state)
		{
			constexpr std::size_t MOST_ENEMIES{ 256 }, MOST_STATES{ 64 };

			if (paths.size() > MOST_ENEMIES) {
				paths.clear();
			}
			auto& states = paths[a_key];
			if (!states.empty() && states.back().state == a_state && a_state != NEW_WALK && a_state != NEW_COVERED_WALK) {
				return;
			}
			if (states.size() >= MOST_STATES) {
				states.erase(states.begin(), states.begin() + MOST_STATES / 2);
			}
			states.push_back({ RE::AITimer::fTimer(), a_state });
		}

		static bool IsCovered(void** a_node)
		{
			return Game::Field<std::uintptr_t>(a_node[0], 0) == REL::ID(1267211).address();  // the kind of path that goes from cover to cover
		}

		static std::int32_t StateOf(void** a_node)
		{
			constexpr std::ptrdiff_t STATE{ 0x14 };
			return Game::Field<std::int32_t>(a_node[0], STATE);
		}

		static void OnStart(void** a_node)
		{
			start(a_node);
			if (const auto area = AreaOf(a_node)) {
				const auto             key = Game::ToKey(Game::Field<void*>(area, UpdateArea::CONTROLLER));
				const std::scoped_lock lock{ mutex };
				Note(key, IsCovered(a_node) ? NEW_COVERED_WALK : NEW_WALK);
				Note(key, StateOf(a_node));
				if (orders.contains(key)) {
					walks[key] = Game::Field<UpdateArea::Shape>(area, UpdateArea::SHAPE).center;
				} else {
					walks.erase(key);
				}
			}
		}

		static void OnUpdate(void** a_node)
		{
			if (!IsOutdated(a_node)) {
				update(a_node);
				return;
			}
			// What the node itself calls when its path is done, with this thread's behavior controller.
			using Finish = void(void*);
			static const REL::Relocation<Finish*>        finish{ REL::ID(1420092) };
			static const REL::Relocation<std::uint32_t*> index{ REL::ID(842564) };
			const auto                                   block = reinterpret_cast<std::byte**>(__readgsqword(0x58))[*index];
			finish(*reinterpret_cast<void**>(block + 0x8F0));
		}

		static bool IsOutdated(void** a_node)
		{
			constexpr float MOVED{ 70.0f };

			const auto area = AreaOf(a_node);
			if (!area) {
				return false;
			}
			const auto             key = Game::ToKey(Game::Field<void*>(area, UpdateArea::CONTROLLER));
			const auto             center = Game::Field<UpdateArea::Shape>(area, UpdateArea::SHAPE).center;
			const std::scoped_lock lock{ mutex };
			Note(key, StateOf(a_node));
			const auto walk = walks.find(key);
			if (walk == walks.end()) {
				return false;
			}
			// Without an order the enemy is on its own again, and has no reason to go on to the old place.
			if (const auto it = orders.find(key); it != orders.end() && (it->second.ended || !it->second.taken || walk->second.GetDistance(center) < MOVED)) {
				return false;
			}
			walks.erase(walk);
			turned.push_back(key);
			return true;
		}

		static inline REL::Relocation<void(void**)> start, update;
	};

	// For a walk back to its area, the game sends an enemy with a gun from cover to cover if the target is far off or out
	// of sight, with a wait of up to 1 or 2 s at each. This is the question whether to do so, asked at 0x11713D0. The
	// answer is no for an order that says direct.
	struct ByCover
	{
		static constexpr std::uint64_t  FROM{ 700925 }, ASKED{ 1235510 };
		static constexpr std::ptrdiff_t CALL{ 0x20 };

		static void Install()
		{
			if (!Walk::Reaches(FROM, CALL, ASKED, 0xE8)) {
				REX::WARN("the choice of a path by cover is not as expected, so enemies wait at cover on their way into a room");
				return;
			}
			ask = REL::ID(ASKED).address();
			REL::GetTrampoline().write_call<5>(REL::ID(FROM).address() + CALL, Ask);
		}

		static bool Ask(RE::Actor* a_enemy, std::uint64_t a_flags)
		{
			{
				const std::scoped_lock lock{ mutex };
				const auto             it = orders.find(Game::ToKey(a_enemy->combatController));
				if (it != orders.end() && it->second.area.direct && !it->second.ended) {
					return false;
				}
			}
			return ask(a_enemy, a_flags);
		}

		static inline REL::Relocation<bool(RE::Actor*, std::uint64_t)> ask;
	};

	// Parts of a combat controller.
	constexpr std::ptrdiff_t LOCK{ 0x30 };
	constexpr std::ptrdiff_t TARGETS{ 0x48 };
	constexpr std::ptrdiff_t AREAS{ 0xE0 };
	constexpr std::ptrdiff_t AREA_COUNT{ 0xF0 };
	constexpr std::ptrdiff_t ACTIVE_AREA{ 0xF8 };
	constexpr std::ptrdiff_t VALID{ 0x2C };  // in an area: one that is off is neither updated nor used
	constexpr std::ptrdiff_t FLAGS{ 0x188 };  // the first four decide whether the areas are updated at all

	bool IsStandard(void* a_area)
	{
		static const auto vtable = REL::ID(UpdateArea::VTABLE).address();
		return a_area && Game::Field<std::uintptr_t>(a_area, 0) == vtable;
	}

	std::span<void*> AreasOf(void* a_controller)
	{
		constexpr std::uint32_t MOST{ 16 };  // more than that isn't an area list
		const auto              areas = Game::Field<void**>(a_controller, AREAS);
		const auto              count = Game::Field<std::uint32_t>(a_controller, AREA_COUNT);
		return areas && count <= MOST ? std::span{ areas, count } : std::span<void*>{};
	}

	// The behavior tree of a combat controller. It has one main thread of behaviors, which can start others beside it.
	// Read from the functions 0x10C7E40 to 0x10C8190. These are not threads of the system.
	namespace Behavior
	{
		constexpr std::ptrdiff_t TREE{ 0x60 };         // in the controller
		constexpr std::ptrdiff_t MAIN_THREAD{ 0x60 };  // in the tree
		constexpr std::ptrdiff_t NODE{ 0x138 };        // in a behavior thread
		constexpr std::ptrdiff_t FLAGS{ 0x150 };
		constexpr std::ptrdiff_t CHILDREN_KIND{ 0x168 };  // the highest bit: the list is stored in place
		constexpr std::ptrdiff_t CHILDREN{ 0x170 };
		constexpr std::ptrdiff_t CHILD_COUNT{ 0x190 };
		constexpr std::ptrdiff_t PARENT{ 0x10 };  // in a node

		// The names inside a class name as the compiler stores it, without the wrapping that all nodes share.
		std::string Shorten(std::string_view a_name)
		{
			std::string text;
			while (!a_name.empty()) {
				const auto       end = a_name.find_first_of("@$");
				std::string_view word = a_name.substr(0, end);
				a_name.remove_prefix(end == a_name.npos ? a_name.size() : end + 1);
				word.remove_prefix(std::min(word.find_last_of("?.") + 1, word.size()));
				// "V", "AV" or "CBV" says that a class follows.
				if (const auto mark = word.find('V'); mark < 3 && mark + 1 < word.size() && word[mark + 1] >= 'A' && word[mark + 1] <= 'Z') {
					word.remove_prefix(mark + 1);
				}
				if (word.size() < 4 || word.contains("W4") || word.starts_with("CombatBehaviorTreeNode") || word.starts_with("CombatBehaviorTreeValue")) {
					continue;
				}
				if (word.starts_with("CombatBehavior")) {
					word.remove_prefix(14);
				}
				text += (text.empty() ? "" : ":") + std::string{ word };
			}
			return text;
		}

		std::string NameOf(void* a_node)
		{
			if (!a_node) {
				return "nothing";
			}
			const auto locator = Game::Field<std::byte**>(a_node, 0)[-1];
			const auto base = locator - Game::Field<std::uint32_t>(locator, 0x14);
			return Shorten(reinterpret_cast<const char*>(base + Game::Field<std::uint32_t>(locator, 0xC) + 0x10));
		}

		void Describe(void* a_thread, int a_depth, std::string& a_text)
		{
			constexpr int           DEEPEST{ 4 };
			constexpr std::uint32_t MOST{ 8 }, IN_PLACE{ 0x80000000 };

			const auto node = Game::Field<void*>(a_thread, NODE);
			const auto parent = node ? Game::Field<void*>(node, PARENT) : nullptr;
			if ((Game::Field<std::uint32_t>(a_thread, FLAGS) & 3) == 0) {
				a_text += std::format("{}{}{}", a_text.empty() ? "" : ", ", NameOf(node), parent ? " in " + NameOf(parent) : "");
			}
			const auto count = Game::Field<std::uint32_t>(a_thread, CHILD_COUNT);
			if (a_depth >= DEEPEST || count > MOST) {
				return;
			}
			const auto children = (Game::Field<std::uint32_t>(a_thread, CHILDREN_KIND) & IN_PLACE) != 0 ? &Game::Field<void*>(a_thread, CHILDREN) :
			                                                                                              Game::Field<void**>(a_thread, CHILDREN);
			for (std::uint32_t i = 0; children && i < count; ++i) {
				if (children[i]) {
					Describe(children[i], a_depth + 1, a_text);
				}
			}
		}
	}
}

void Orders::Install()
{
	REL::Relocation<std::uintptr_t> vtable{ REL::ID(UpdateArea::VTABLE) };
	UpdateArea::original = vtable.write_vfunc(UpdateArea::SLOT, UpdateArea::Hook);
	Walk::Install();
	ByCover::Install();
}

void Orders::Set(const std::unordered_map<Awareness::Key, Area>& a_orders)
{
	constexpr std::size_t MOST_WALKS{ 256 };  // most of them are over by then

	const float            now = RE::AITimer::fTimer();
	const std::scoped_lock lock{ mutex };
	if (walks.size() > MOST_WALKS) {
		walks.clear();
	}
	std::erase_if(orders, [&](auto& a_entry) {
		auto& [key, order] = a_entry;
		if (!a_orders.contains(key) && !order.ended) {
			order.ended = now;
		}
		return !a_orders.contains(key) && (!order.changed || now - *order.ended > KEEP_ENDED || now < *order.ended);
	});
	for (const auto& [key, area] : a_orders) {
		auto& entry = orders[key];
		if (entry.ended || entry.area.place != area.place || entry.area.radius != area.radius || entry.area.direct != area.direct) {
			entry = { area, false, entry.changed, std::nullopt, now, entry.pressed };
		}
	}
}

std::vector<Awareness::Key> Orders::TakeTurned()
{
	const std::scoped_lock lock{ mutex };
	return std::exchange(turned, {});
}

bool Orders::IsTaken(Awareness::Key a_enemy)
{
	const std::scoped_lock lock{ mutex };
	const auto             it = orders.find(a_enemy);
	return it != orders.end() && it->second.taken && !it->second.ended;
}

Orders::Pressed Orders::Press(void* a_controller)
{
	constexpr float PATIENCE{ 0.75f };  // the game's own updates come every quarter to half a second

	constexpr float PAUSE{ 1.0f };      // between two tries to switch an area on

	if (!a_controller) {
		return Pressed::kNothing;
	}
	const auto  key = Game::ToKey(a_controller);
	const float now = RE::AITimer::fTimer();
	bool        due = false, late = false, mayWake = false;
	{
		const std::scoped_lock lock{ mutex };
		const auto             it = orders.find(key);
		if (it == orders.end()) {
			return Pressed::kNothing;
		}
		const auto& order = it->second;
		late = (order.ended || !order.taken) && now - order.ended.value_or(order.since) >= PATIENCE;
		due = late || (order.area.now && !order.taken && !order.ended);
		mayWake = now - order.pressed >= PAUSE || now < order.pressed;  // also after the order, so that none stays off
	}
	if (!due && !mayWake) {
		return Pressed::kNothing;
	}
	// The lock the game holds while it updates the areas. Never waited for: there is a next time.
	auto&                  spin = Game::Field<RE::BSSpinLock>(a_controller, LOCK);
	const std::unique_lock lock{ spin, std::try_to_lock };
	if (!lock) {
		return Pressed::kNothing;
	}
	for (const auto area : AreasOf(a_controller)) {
		if (!IsStandard(area) || !Game::Field<void*>(area, UpdateArea::SPACE)) {
			continue;
		}
		auto&      valid = Game::Field<std::uint8_t>(area, VALID);
		const bool wake = !valid && mayWake;
		if (wake) {
			valid = 1;
			const std::scoped_lock ordersLock{ mutex };
			if (const auto it = orders.find(key); it != orders.end()) {
				it->second.pressed = now;
			}
		}
		if (due || wake) {
			UpdateArea::Hook(area);
		}
		if (wake) {
			// The game's own choice of the area in force, which it makes after each update.
			using PickArea = void(void*);
			static const REL::Relocation<PickArea*> pickArea{ REL::ID(180609) };
			pickArea(a_controller);
		}
		return wake ? Pressed::kOff : late ? Pressed::kLate : Pressed::kNothing;
	}
	return Pressed::kNothing;
}

std::optional<std::string> Orders::Doing(RE::Actor& a_enemy)
{
	const auto controller = a_enemy.combatController;
	// Only for an enemy near the player the game holds this lock while the behaviors run. The others have another update.
	using GetLevel = std::int32_t(const RE::Actor*);
	static const REL::Relocation<GetLevel*> getLevel{ REL::ID(798055) };
	if (!controller || getLevel(&a_enemy) != 0) {
		return std::nullopt;
	}
	const std::unique_lock lock{ Game::Field<RE::BSSpinLock>(controller, LOCK), std::try_to_lock };
	if (!lock) {
		return std::nullopt;
	}
	const auto tree = Game::Field<void*>(controller, Behavior::TREE);
	const auto thread = tree ? Game::Field<void*>(tree, Behavior::MAIN_THREAD) : nullptr;
	if (!thread) {
		return std::nullopt;
	}
	std::string text;
	Behavior::Describe(thread, 0, text);
	return text;
}

std::string Orders::WalkSince(Awareness::Key a_enemy, float a_since)
{
	const std::scoped_lock lock{ mutex };
	std::string            text;
	if (const auto it = paths.find(a_enemy); it != paths.end()) {
		for (const auto& [time, state] : it->second) {
			if (time >= a_since) {
				text += std::format("{}{:.2f} s {}", text.empty() ? "" : ", ", time - a_since, state == NEW_WALK ? "new walk" : state == NEW_COVERED_WALK ? "new walk by cover" : std::to_string(state));
			}
		}
	}
	return text.empty() ? "no walk" : text;
}

std::string Orders::Describe(void* a_controller)
{
	if (!a_controller) {
		return "no combat controller";
	}
	auto&                  spin = Game::Field<RE::BSSpinLock>(a_controller, LOCK);
	const std::unique_lock lock{ spin, std::try_to_lock };
	if (!lock) {
		return "busy";
	}
	const auto active = Game::Field<void*>(a_controller, ACTIVE_AREA);
	const auto targets = Game::Field<void*>(a_controller, TARGETS);
	auto       text = std::format("flags {:02X} {:02X} {:02X} {:02X} {:02X}, targets {:02X} {:02X}, active area {}", Game::Field<std::uint8_t>(a_controller, FLAGS),
		Game::Field<std::uint8_t>(a_controller, FLAGS + 1), Game::Field<std::uint8_t>(a_controller, FLAGS + 2), Game::Field<std::uint8_t>(a_controller, FLAGS + 3),
		Game::Field<std::uint8_t>(a_controller, FLAGS + 4), targets ? Game::Field<std::uint8_t>(targets, 0x6C) : 0,
		targets ? Game::Field<std::uint8_t>(targets, 0x6D) : 0, active ? IsStandard(active) ? "standard" : "of another kind" : "none");
	for (const auto area : AreasOf(a_controller)) {
		if (area) {
			text += std::format("; {} valid {} on {} priority {} updated {:.1f} s ago every {:.2f} s", IsStandard(area) ? "standard" : "other",
				Game::Field<std::uint8_t>(area, 0x2C), Game::Field<std::uint8_t>(area, 0x2D), Game::Field<std::int32_t>(area, 0x28),
				RE::AITimer::fTimer() - Game::Field<float>(area, UpdateArea::UPDATED), Game::Field<float>(area, UpdateArea::INTERVAL));
		}
	}
	return text;
}
