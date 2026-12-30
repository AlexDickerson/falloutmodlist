#include "AimCorrection.h"
#include "Distance.h"
#include "Sound.h"
#include "Speed.h"

#include <Startup.h>

namespace
{
	constexpr std::string_view PLUGIN_FILE{ "IronManBallistics.esp" };
	constexpr RE::TESFormID    SHARED_ID{ 0xF00 };

	// Projectiles that attachments put on guns of different calibers. Filled once, before any save loads, and only read
	// after that. Empty means that nothing changes.
	std::unordered_set<const RE::BGSProjectile*> shared;

	// The two fly-by sounds in Fallout4.esm: FXProjectileBulletBySupersonic and FXProjectileBulletBy. Set with the list
	// above, and null until then.
	constexpr RE::TESFormID         CRACK_ID{ 0x54A65 };
	constexpr RE::TESFormID         PASS_BY_ID{ 0x1D565 };
	const RE::BGSSoundDescriptorForm* crack{ nullptr };
	const RE::BGSSoundDescriptorForm* passBy{ nullptr };

	bool CallsTo(std::uintptr_t a_call, std::uint64_t a_target)
	{
		std::int32_t distance = 0;
		std::memcpy(&distance, reinterpret_cast<const void*>(a_call + 1), sizeof(distance));
		return *reinterpret_cast<const std::uint8_t*>(a_call) == 0xE8 && a_call + 5 + distance == REL::ID(a_target).address();
	}

	Flight FlightOf(const RE::BGSProjectile& a_projectile)
	{
		constexpr auto MISSILE = static_cast<std::uint32_t>(RE::BGSProjectile::BGSProjectileFlags::kMotionMissile);
		return { (a_projectile.data.flags & MISSILE) != 0, a_projectile.data.speed };
	}

	float FactorFor(const RE::BGSProjectile* a_fired, const RE::TESAmmo* a_round, const char* a_use)
	{
		if (!a_fired || !a_round || !a_round->data.projectile || !shared.contains(a_fired)) {
			return 1.0f;
		}
		const auto  fired = FlightOf(*a_fired);
		const float factor = SpeedFactor(fired, FlightOf(*a_round->data.projectile));

		// Each pair once, so automatic fire doesn't flood the log.
		using Logged = std::tuple<std::string_view, RE::TESFormID, RE::TESFormID>;
		static std::mutex       mutex;
		static std::set<Logged> logged;
		const std::scoped_lock  lock{ mutex };
		if (logged.emplace(a_use, a_fired->GetFormID(), a_round->GetFormID()).second) {
			REX::INFO("{}: projectile {:08X} with round {:08X} flies at {:.0f} instead of {:.0f}",
				a_use, a_fired->GetFormID(), a_round->GetFormID(), fired.speed * factor, fired.speed);
		}
		return factor;
	}

	// Projectile::GetWeaponSpeedMult, which is 1 for everything but arrows. The game multiplies the speed by it.
	struct BulletSpeed
	{
		static constexpr std::size_t   SLOT{ 0xD4 };
		static constexpr std::uint64_t EXPECTED{ 333451 };

		static float Hook(const RE::Projectile* a_bullet)
		{
			const auto base = a_bullet->GetObjectReference();
			return FactorFor(base ? base->As<RE::BGSProjectile>() : nullptr, a_bullet->ammoSource, "bullet");
		}

		static bool Matches()
		{
			const auto slots = reinterpret_cast<const std::uintptr_t*>(RE::MissileProjectile::VTABLE[0].address());
			return slots[SLOT] == REL::ID(EXPECTED).address();
		}

		static void Install()
		{
			REL::Relocation<std::uintptr_t> vtable{ RE::MissileProjectile::VTABLE[0] };
			vtable.write_vfunc(SLOT, Hook);
		}
	};

	// Where an NPC's aim asks for the speed of its bullet, to lead a moving target and allow for drop. It reads the
	// record, not the slot above.
	struct AimSpeed
	{
		static constexpr std::uint64_t  AIM_CONTROLLER{ 410093 };
		static constexpr std::ptrdiff_t CALL{ 0x244 };
		static constexpr std::uint64_t  TARGET{ 527830 };

		static float Hook(RE::Actor* a_actor, const RE::BGSProjectile* a_projectile, const void* a_weapon)
		{
			const float speed = original(a_actor, a_projectile, a_weapon);
			if (!a_actor) {
				return speed;
			}
			// Thrown weapons sit in another equip index.
			static const REL::Relocation<const RE::BGSEquipIndex*> gunIndex{ REL::ID(1148511) };
			return AimCorrection::Speed(speed, FactorFor(a_projectile, a_actor->GetCurrentAmmo(*gunIndex), "enemy aim"));
		}

		static inline float (*original)(RE::Actor*, const RE::BGSProjectile*, const void*){ nullptr };

		static bool Matches() { return CallsTo(REL::ID(AIM_CONTROLLER).address() + CALL, TARGET); }

		static void Install()
		{
			original = reinterpret_cast<decltype(original)>(REL::ID(TARGET).address());
			REL::GetTrampoline().write_call<5>(REL::ID(AIM_CONTROLLER).address() + CALL, Hook);
		}
	};

	// Moves a projectile one frame and tests that step for hits. The game adds the whole step to the distance flown, also
	// when the projectile stops halfway, and the damage lost over range goes by that distance. At 60 frames per second a
	// 5.56 round counted as up to 15 m farther away than it was.
	struct HitDistance
	{
		static constexpr std::uint64_t  FLIGHT{ 374891 };
		static constexpr std::ptrdiff_t CALL{ 0xC8 };
		static constexpr std::uint64_t  TARGET{ 627398 };

		static void Hook(RE::Projectile* a_bullet, const RE::NiPoint3* a_start, const RE::NiPoint3* a_end)
		{
			if (!a_bullet || !a_start || !a_bullet->IsMissileProjectile()) {
				return original(a_bullet, a_start, a_end);
			}
			// Copies, because the start can be the projectile's own position.
			const Point start{ a_start->x, a_start->y, a_start->z };
			const auto  position = a_bullet->data.location;
			const float distance = a_bullet->distanceMoved;
			const auto  impacts = a_bullet->impacts.size();
			original(a_bullet, a_start, a_end);

			// A round that passed through something flies on, and needs the whole step.
			const auto& now = a_bullet->data.location;
			const bool  stopped = now.x == position.x && now.y == position.y && now.z == position.z;
			if (stopped && a_bullet->impacts.size() > impacts) {
				const auto& hit = a_bullet->impacts.back().location;
				a_bullet->distanceMoved = DistanceAtImpact(distance, a_bullet->movementDelta, start, { hit.x, hit.y, hit.z });
			}
		}

		static inline void (*original)(RE::Projectile*, const RE::NiPoint3*, const RE::NiPoint3*){ nullptr };

		static bool Matches() { return CallsTo(REL::ID(FLIGHT).address() + CALL, TARGET); }

		static void Install()
		{
			original = reinterpret_cast<decltype(original)>(REL::ID(TARGET).address());
			REL::GetTrampoline().write_call<5>(REL::ID(FLIGHT).address() + CALL, Hook);
		}
	};

	// The call that starts the sound of a bullet going past the listener. The sound comes from the projectile's record,
	// which an attachment may have swapped, so take the loaded round's instead. The game has already decided by the
	// record's own sound that the bullet is close enough to be heard.
	struct FlyBySound
	{
		static constexpr std::uint64_t  UPDATE{ 1336114 };
		static constexpr std::ptrdiff_t CALL{ 0xCB3 };
		static constexpr std::uint64_t  TARGET{ 713629 };

		// The game passes the address of the handle inside the projectile.
		static constexpr std::size_t HANDLE_OFFSET{ 0x1B0 };
		static_assert(offsetof(RE::Projectile, sndHandle) == HANDLE_OFFSET);

		static void Hook(RE::BSSoundHandle* a_handle, RE::BGSSoundDescriptorForm* a_sound, float a_distance)
		{
			const auto bullet = reinterpret_cast<const RE::Projectile*>(reinterpret_cast<std::uintptr_t>(a_handle) - HANDLE_OFFSET);
			const auto round = bullet->ammoSource;
			if (round && round->data.projectile) {
				const auto sound = PassBySound(a_sound, round->data.projectile->data.activeSoundLoop, crack, passBy);
				if (sound != a_sound) {
					Log(*round, *sound);
					a_sound = sound;
				}
			}
			original(a_handle, a_sound, a_distance);
		}

		// Each round once.
		static void Log(const RE::TESAmmo& a_round, const RE::BGSSoundDescriptorForm& a_sound)
		{
			static std::mutex              mutex;
			static std::set<RE::TESFormID> logged;
			const std::scoped_lock         lock{ mutex };
			if (logged.emplace(a_round.GetFormID()).second) {
				REX::INFO("fly-by: round {:08X} plays sound {:08X}", a_round.GetFormID(), a_sound.GetFormID());
			}
		}

		static inline void (*original)(RE::BSSoundHandle*, RE::BGSSoundDescriptorForm*, float){ nullptr };

		static bool Matches() { return CallsTo(REL::ID(UPDATE).address() + CALL, TARGET); }

		static void Install()
		{
			original = reinterpret_cast<decltype(original)>(REL::ID(TARGET).address());
			REL::GetTrampoline().write_call<5>(REL::ID(UPDATE).address() + CALL, Hook);
		}
	};

	void Start()
	{
		const auto data = RE::TESDataHandler::GetSingleton();
		const auto list = data ? data->LookupForm<RE::BGSListForm>(SHARED_ID, PLUGIN_FILE) : nullptr;
		if (!list) {
			REX::ERROR("{} or its list of shared projectiles is missing, so nothing is changed", PLUGIN_FILE);
			return;
		}
		for (const auto form : list->arrayOfForms) {
			if (const auto projectile = form ? form->As<RE::BGSProjectile>() : nullptr) {
				shared.insert(projectile);
			} else {
				REX::WARN("an entry of the list of shared projectiles is not a projectile");
			}
		}
		REX::INFO("{} shared projectiles", shared.size());

		crack = data->LookupForm<RE::BGSSoundDescriptorForm>(CRACK_ID, "Fallout4.esm");
		passBy = data->LookupForm<RE::BGSSoundDescriptorForm>(PASS_BY_ID, "Fallout4.esm");
		if (!crack || !passBy) {
			REX::ERROR("a fly-by sound of Fallout4.esm is missing, so those sounds are not changed");
		}
	}

	void OnMessage(F4SE::MessagingInterface::Message* a_message)
	{
		if (static bool started = false;
			a_message->type == F4SE::MessagingInterface::kGameDataReady && a_message->data && !std::exchange(started, true)) {
			Start();
		}
	}
}

// F4SE 0.6.23 loads a plugin only if it exports F4SEPlugin_Query as well as F4SEPlugin_Load.
F4SE_PLUGIN_QUERY(const F4SE::QueryInterface* a_f4se, F4SE::PluginInfo* a_info)
{
	a_info->infoVersion = F4SE::PluginInfo::kVersion;
	a_info->name = "BulletSpeed";
	a_info->version = 3;
	return !a_f4se->IsEditor() && a_f4se->RuntimeVersion() == F4SE::RUNTIME_1_10_163;
}

F4SE_PLUGIN_LOAD(const F4SE::LoadInterface* a_f4se)
{
	if (a_f4se->IsEditor() || a_f4se->RuntimeVersion() != F4SE::RUNTIME_1_10_163) {
		return false;
	}
	Startup::Init(a_f4se, { .trampoline = true, .trampolineSize = 64 });
	constexpr auto UNEXPECTED{ "this Fallout4.exe is not laid out as expected, or another plugin changed it, so {} is not changed" };
	if (HitDistance::Matches()) {
		HitDistance::Install();
		REX::INFO("damage over range goes by the distance to the target");
	} else {
		REX::ERROR(UNEXPECTED, "damage over range");
	}
	if (FlyBySound::Matches()) {
		FlyBySound::Install();
		REX::INFO("fly-by sound goes by the loaded round");
	} else {
		REX::ERROR(UNEXPECTED, "fly-by sound");
	}
	// Both or neither: with only the first, enemies would aim for the old speed.
	if (BulletSpeed::Matches() && AimSpeed::Matches()) {
		BulletSpeed::Install();
		AimSpeed::Install();
	} else {
		REX::ERROR(UNEXPECTED, "bullet speed");
	}

	// Returning false would unload the DLL while the game still calls its hooks.
	F4SE::GetMessagingInterface()->RegisterListener(OnMessage);
	return true;
}
