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
			entry = { area, false, entry.changed, std::nullopt };
		}
	}
}

bool Orders::IsTaken(Awareness::Key a_enemy)
{
	const std::scoped_lock lock{ mutex };
	const auto             it = orders.find(a_enemy);
	return it != orders.end() && it->second.taken && !it->second.ended;
}
