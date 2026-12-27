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
}

void Orders::Install()
{
	REL::Relocation<std::uintptr_t> vtable{ REL::ID(UpdateArea::VTABLE) };
	UpdateArea::original = vtable.write_vfunc(UpdateArea::SLOT, UpdateArea::Hook);
}

void Orders::Set(const std::unordered_map<Awareness::Key, Area>& a_orders)
{
	const float            now = RE::AITimer::fTimer();
	const std::scoped_lock lock{ mutex };
	std::erase_if(orders, [&](auto& a_entry) {
		auto& [key, order] = a_entry;
		if (!a_orders.contains(key) && !order.ended) {
			order.ended = now;
		}
		return !a_orders.contains(key) && (!order.changed || now - *order.ended > KEEP_ENDED || now < *order.ended);
	});
	for (const auto& [key, area] : a_orders) {
		auto& entry = orders[key];
		if (entry.ended || entry.area.place != area.place || entry.area.radius != area.radius) {
			entry = { area, false, entry.changed, std::nullopt, now, entry.pressed };
		}
	}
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
