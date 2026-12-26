#include "Flashlight.h"

#include "Game.h"

// Read from a disassembly of 1.10.163: each time somebody looks for an actor, 421115 gathers what counts for that actor and
// 1267425 turns it into a level. Both let the actor's perks change single numbers, through BGSEntryPoint::HandleEntryPoint.
// The hooks come right after the perks, so there is no perk to add or to leave behind in a save.
namespace
{
	std::atomic<bool> enabledBright{ true };
	std::atomic<bool> enabledNoticed{ true };
	std::atomic<bool> lit{ false };  // the light is on, and it makes the player easier to see

	constexpr std::uint64_t HANDLE_ENTRY_POINT{ 714336 };

	// Detection can run on several threads at once.
	bool GivesAway(const RE::Actor* a_actor)
	{
		return lit && a_actor && a_actor == RE::PlayerCharacter::GetSingleton();
	}

	using Entry = RE::BGSEntryPoint::ENTRY_POINT;

	struct Light
	{
		static constexpr float BRIGHT{ 1500.0f };  // 10 times what the brightest sun counts for

		static void Hook(Entry a_entry, RE::Actor* a_actor, void* a_observer, float* a_value)
		{
			original(a_entry, a_actor, a_observer, a_value);
			if (GivesAway(a_actor)) {
				*a_value = BRIGHT;
			}
		}

		static inline void (*original)(Entry, RE::Actor*, void*, float*){ nullptr };
	};

	struct Sneak
	{
		static void Hook(Entry a_entry, RE::Actor* a_actor, void* a_observer, float* a_value)
		{
			original(a_entry, a_actor, a_observer, a_value);
			if (GivesAway(a_actor)) {
				*a_value *= 0.5f;
			}
		}

		static inline void (*original)(Entry, RE::Actor*, void*, float*){ nullptr };
	};

	struct Movement
	{
		static void Hook(Entry a_entry, RE::Actor* a_actor, void* a_observer, float* a_value)
		{
			original(a_entry, a_actor, a_observer, a_value);
			if (GivesAway(a_actor)) {
				*a_value *= 2.0f;
			}
		}

		static inline void (*original)(Entry, RE::Actor*, void*, float*){ nullptr };
	};

	// Perks that hide running don't hide a light that bobs along.
	struct IgnoreRunning
	{
		static void Hook(Entry a_entry, RE::Actor* a_actor, float* a_value)
		{
			original(a_entry, a_actor, a_value);
			if (GivesAway(a_actor)) {
				*a_value = 0.0f;
			}
		}

		static inline void (*original)(Entry, RE::Actor*, float*){ nullptr };
	};

	// Another of our plugins may have wrapped the same call, so it only has to be a call.
	template <class H>
	bool Wrap(std::uint64_t a_function, std::ptrdiff_t a_offset)
	{
		const auto address = REL::ID(a_function).address() + a_offset;
		if (*reinterpret_cast<const std::uint8_t*>(address) != 0xE8) {
			REX::ERROR("flashlight: no call at {:X}", address);
			return false;
		}
		H::original = reinterpret_cast<decltype(H::original)>(REL::GetTrampoline().write_call<5>(address, H::Hook));
		return true;
	}

	// Whether the light falls on somebody who would mind. In a fight it only makes the player easier to see: the plans of a
	// group take every noise there for a shot.
	const RE::Actor* FindWitness(RE::PlayerCharacter& a_player)
	{
		constexpr float REACH{ 20.0f };  // meters

		const auto lists = RE::ProcessLists::GetSingleton();
		if (!lists) {
			return nullptr;
		}
		const auto       from = Game::ToPoint(a_player.GetPosition());
		const RE::Actor* witness = nullptr;
		for (const auto& handle : lists->highActorHandles) {
			const auto actor = handle.get();
			if (!actor || actor.get() == &a_player || actor->IsDead(false) || !actor->GetHostileToActor(&a_player)) {
				continue;
			}
			if (actor->combatController) {
				return nullptr;
			}
			bool looked = false;
			if (!witness && Game::ToPoint(actor->GetPosition()).DistanceTo(from) <= REACH * Game::UNITS_PER_METER &&
				a_player.HasLOSToTarget(actor.get(), &looked)) {
				witness = actor.get();
			}
		}
		return witness;
	}
}

void Flashlight::Install()
{
	const bool light = Wrap<Light>(421115, 0x755);
	const bool sneak = Wrap<Sneak>(421115, 0x6B2);
	const bool running = Wrap<IgnoreRunning>(421115, 0x6CC);
	const bool movement = Wrap<Movement>(1267425, 0x32B);
	REX::INFO("flashlight: light {}, sneak skill {}, running {}, movement {}", light, sneak, running, movement);
}

void Flashlight::Set(const Settings& a_settings)
{
	enabledBright = a_settings.bright;
	enabledNoticed = a_settings.noticed;
	REX::INFO("flashlight: easier to see {}, noticed from behind {}", a_settings.bright, a_settings.noticed);
}

void Flashlight::Update(RE::PlayerCharacter& a_player, float a_now)
{
	constexpr float        EVERY{ 3.0f };
	constexpr float        AFTER_SHOT{ 2.0f };  // the player has one noise at a time, and this one mustn't replace a shot
	constexpr std::int32_t LOUDNESS{ 100 };

	static float next{ 0.0f };
	static float lastShot{ -AFTER_SHOT };

	const bool on = a_player.IsPipboyLightOn();
	if (const bool now = on && enabledBright; lit.exchange(now) != now) {
		REX::INFO("flashlight: the player is {}", now ? "easy to see" : "as hard to see as without it");
	}
	if (a_player.gunState == RE::GUN_STATE::kFire || a_player.gunState == RE::GUN_STATE::kFireSighted) {
		lastShot = a_now;
	}
	if (lastShot > a_now) {
		lastShot = a_now - AFTER_SHOT;  // an earlier save was loaded
	}
	if (!on || !enabledNoticed) {
		next = a_now;
		return;
	}
	if ((a_now < next && next <= a_now + EVERY) || a_now - lastShot < AFTER_SHOT) {
		return;
	}
	next = a_now + EVERY;
	const auto process = a_player.currentProcess;
	const auto witness = process ? FindWitness(a_player) : nullptr;
	if (witness) {
		REX::INFO("flashlight: it falls on {:08X}", witness->GetFormID());
		process->SetActorsDetectionEvent(&a_player, a_player.GetPosition(), LOUDNESS, &a_player);
	}
}
