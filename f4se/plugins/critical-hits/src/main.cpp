#include "CriticalEffects.h"
#include "Rule.h"
#include "Settings.h"

#include <GunFamilies.h>
#include <Startup.h>

#include <algorithm>
#include <array>
#include <atomic>
#include <chrono>
#include <cstring>
#include <fstream>
#include <iterator>
#include <unordered_map>
#include <utility>
#include <vector>

// How 1.10.163 decides on a critical hit, read from a disassembly of Fallout4.exe:
//   0xFBEA70 builds a hit by a projectile, 0xFBE300 one by melee and 0xFBEF10 one by an explosion. Each of them:
//     - puts the weapon's damage in healthDamage. For a projectile that is the whole shot, all pellets together.
//     - calls 0xFC1B00, which rolls for a critical hit and returns the physical damage it adds.
//     - calls ApplyDamageTypes, which adds energy damage and the like. What it added is then multiplied by
//       criticalDamageMult.
//     - applies damage perks, adds the critical damage, finds the limb and lets armor reduce the sum.
//       A critical hit adds no damage here, so this only has to remove what the game would add.
//   0xFC1B00 takes the chance from the attacker's CritChance value, 0 for everyone in the base game, and lets perks change
//            it (Mod My Critical Hit Chance, Mod Enemy Critical Hit Chance). It rolls for every hit, in VATS or not. It
//            skips the roll for damage estimates. A VATS critical is decided elsewhere and only noted here.
//   0xD60440 carries out queued actor tasks. For a hit it calls Actor::DoHitMe, for a shot TESObjectWEAP::Fire. DoHitMe
//            takes targetedLimbDamage off the limb, and staggers the target if stagger is above 0.
//   0xEBC170 tells the player about their own hits. For a critical one it shows the text, then for any hit it asks for the
//            hit marker (0xAE2A40). The HUD's FlashHitIndicator answers that in slot 2 of its vtable, by playing its clip.
//   Enemies in cover: the combat AI is a tree of nodes, whose vtables have Update in slot 4. CombatBehaviorWaitBehindCover
//            stays down for a time it picked at the start. AttackFromCover and BlindFireFromCover end by leaving the node
//            (0x10C7BE0), after which the AI goes on with its next choice.
namespace
{
	constexpr const char* INI_FILE{ "Data/F4SE/Plugins/CriticalHits.ini" };

	using HitFlag = RE::HitData::Flag;

	// The hit the game is rolling for, on this thread.
	struct Roll
	{
		const RE::HitData* hit{ nullptr };
		bool               ours{ false };    // false: the game's own chance applies, as in VATS or for a bash
		float              luck{ 0.0f };     // perks and items add to this
		float              perLuck{ 0.0f };  // percent
		float              extra{ 0.0f };    // percent, from the weapon
	};

	// Filled once, before any save loads, and only read after that. Hits arrive on several threads.
	Settings                                          settings;
	std::unordered_map<RE::TESFormID, std::string>    familyByGun;
	std::unordered_map<RE::TESFormID, float>          bonusByWeapon;
	std::vector<std::pair<const RE::BGSKeyword*, float>> bonusByKeyword;
	std::vector<const RE::TESForm*>                   staggerImmune;  // races and keywords

	Rule::SharedRolls sharedRolls;

	thread_local const Roll* currentRoll{ nullptr };

	const RE::TESObjectWEAP* WeaponOf(const RE::HitData& a_hit)
	{
		const auto form = a_hit.weapon.object;
		return form && form->Is(RE::ENUM_FORM_ID::kWEAP) ? static_cast<const RE::TESObjectWEAP*>(form) : nullptr;
	}

	const RE::TESObjectWEAP::InstanceData& DataOf(const RE::HitData& a_hit, const RE::TESObjectWEAP& a_weapon)
	{
		const auto instance = static_cast<const RE::TESObjectWEAP::InstanceData*>(a_hit.weapon.instanceData.get());
		return instance ? *instance : a_weapon.weaponData;
	}

	// VATS keeps its own critical hits.
	bool IsVATS(const RE::HitData& a_hit, const RE::Actor* a_attacker)
	{
		if (a_hit.VATSCommand) {
			return true;
		}
		const auto vats = RE::VATS::GetSingleton();
		return vats && a_attacker == RE::PlayerCharacter::GetSingleton() && vats->mode.underlying() == static_cast<std::uint32_t>(RE::VATS::VATS_MODE_ENUM::kPlayback);
	}

	// Hitting someone with a gun. The Basher perk has its own chance for that.
	bool IsBash(const RE::HitData& a_hit, const RE::TESObjectWEAP::InstanceData& a_data)
	{
		return a_hit.flags.any(HitFlag::kBash) || (a_hit.flags.any(HitFlag::kMeleeAttack) && a_data.type == RE::WEAPON_TYPE::kGun);
	}

	bool HasKeyword(const RE::BGSKeywordForm* a_keywords, const RE::BGSKeyword* a_keyword)
	{
		if (a_keywords && a_keywords->keywords) {
			for (std::uint32_t i = 0; i < a_keywords->numKeywords; ++i) {
				if (a_keywords->keywords[i] == a_keyword) {
					return true;
				}
			}
		}
		return false;
	}

	bool Fires(const RE::HitData& a_hit, const RE::TESObjectWEAP::InstanceData& a_data, RE::BGSProjectile::BGSProjectileFlags a_kind)
	{
		const auto* projectile = a_data.rangedData ? a_data.rangedData->overrideProjectile : nullptr;
		if (!projectile && a_hit.ammo) {
			projectile = a_hit.ammo->data.projectile;
		}
		return projectile && (projectile->data.flags & static_cast<std::uint32_t>(a_kind));
	}

	// The type of weapon, as the ini names it.
	std::string_view TypeOf(const RE::HitData& a_hit, const RE::TESObjectWEAP& a_weapon, const RE::TESObjectWEAP::InstanceData& a_data)
	{
		if (a_hit.flags.any(HitFlag::kExplosion) || a_data.type == RE::WEAPON_TYPE::kGrenade || a_data.type == RE::WEAPON_TYPE::kMine) {
			return "explosion";
		}
		if (a_data.type != RE::WEAPON_TYPE::kGun) {
			return "melee";
		}
		if (const auto found = familyByGun.find(a_weapon.GetFormID()); found != familyByGun.end()) {
			return found->second;
		}
		return Fires(a_hit, a_data, RE::BGSProjectile::BGSProjectileFlags::kExplosion) ? "explosion" : "other";
	}

	Roll RollFor(const RE::HitData& a_hit)
	{
		Roll       roll{ &a_hit };
		const auto weapon = WeaponOf(a_hit);
		const auto attacker = a_hit.aggressor.get();
		if (!weapon || !attacker || !settings.AppliesTo(attacker.get() == RE::PlayerCharacter::GetSingleton()) || IsVATS(a_hit, attacker.get())) {
			return roll;
		}
		const auto& data = DataOf(a_hit, *weapon);
		if (IsBash(a_hit, data)) {
			return roll;
		}
		roll.ours = true;
		roll.perLuck = settings.PerLuck(TypeOf(a_hit, *weapon, data));

		const auto values = RE::ActorValue::GetSingleton();
		roll.luck = values && values->luck ? std::max(0.0f, attacker->GetActorValue(*values->luck)) : 0.0f;
		if (const auto found = bonusByWeapon.find(weapon->GetFormID()); found != bonusByWeapon.end()) {
			roll.extra += found->second;
		}
		for (const auto& [keyword, bonus] : bonusByKeyword) {
			if (HasKeyword(data.keywords, keyword) || HasKeyword(weapon, keyword)) {
				roll.extra += bonus;
			}
		}
		return roll;
	}

	const RE::Projectile* ProjectileOf(const RE::TESObjectREFR* a_ref)
	{
		if (!a_ref) {
			return nullptr;
		}
		const auto type = a_ref->GetFormType();
		return type >= RE::ENUM_FORM_ID::kPMIS && type <= RE::ENUM_FORM_ID::kPBAR ? static_cast<const RE::Projectile*>(a_ref) : nullptr;
	}

	// The attacker's CritChance value, which items can raise. Only the roll asks for it. Perks then change the result.
	struct BaseChance
	{
		static float Hook(RE::Actor* a_attacker)
		{
			const auto chance = original(a_attacker);
			return currentRoll ? CriticalEffects::Chance(chance, currentRoll->ours, currentRoll->luck) : chance;
		}

		static inline float (*original)(RE::Actor*){ nullptr };
	};

	// The game compares this with the chance, which by now is Luck and what perks and items added to it. The gun's percent
	// per Luck comes in here, because it applies to all of that.
	struct RandomRoll
	{
		static float Hook()
		{
			if (!currentRoll || !currentRoll->ours) {
				return original();
			}
			return Rule::RollAgainstLuck(Shared(*currentRoll->hit), currentRoll->perLuck, currentRoll->extra);
		}

		// The same for all pellets of a blast.
		static float Shared(const RE::HitData& a_hit)
		{
			const auto weapon = WeaponOf(a_hit);
			const auto ranged = weapon && !a_hit.flags.any(HitFlag::kExplosion) ? DataOf(a_hit, *weapon).rangedData : nullptr;
			if (!ranged || ranged->numProjectiles <= 1) {
				return original();
			}
			const auto source = a_hit.sourceRef.get();
			const auto pellet = ProjectileOf(source.get());
			if (!pellet) {
				return original();
			}
			auto shooter = a_hit.aggressor;  // a copy, because get_handle isn't const
			return sharedRolls.Get(shooter.get_handle(), weapon->GetFormID(), RE::AITimer::fTimer() - pellet->age, original);
		}

		static inline float (*original)(){ nullptr };
	};

	// Rolls, and returns the physical damage a critical hit adds. The game would multiply the weapon's damage.
	struct CriticalHit
	{
		static float Hook(RE::HitData* a_hit)
		{
			const auto roll = RollFor(*a_hit);
			const auto outer = std::exchange(currentRoll, &roll);
			const auto fromGame = original(a_hit);
			currentRoll = outer;

			if (!roll.ours || !a_hit->flags.any(HitFlag::kCritical)) {
				return fromGame;
			}
			a_hit->criticalDamageMult = 1.0f;  // the same for energy damage
			return 0.0f;
		}

		static inline float (*original)(RE::HitData*){ nullptr };
	};

	constexpr float UNITS_PER_METER{ 70.0f };

	// By the enemy's combat controller, which is what the AI knows them by.
	Rule::Deadlines suppressed;
	// By the target's form ID.
	Rule::Deadlines staggered;
	// By the target's form ID. The pellets of a blast arrive together, and one line in the log is enough for them.
	Rule::Deadlines logged;

	std::uintptr_t ControllerOf(const RE::Actor& a_actor)
	{
		return reinterpret_cast<std::uintptr_t>(a_actor.combatController);
	}

	bool ResistsStagger(const RE::Actor& a_target)
	{
		return RE::PowerArmor::ActorInPowerArmor(a_target) || std::ranges::any_of(staggerImmune, [&](const RE::TESForm* a_form) {
			return a_form == a_target.GetRace() ||
			       (a_form->Is(RE::ENUM_FORM_ID::kKYWD) && a_target.HasKeywordHelper(static_cast<const RE::BGSKeyword*>(a_form), nullptr));
		});
	}

	void RefillActionPoints(RE::Actor& a_attacker)
	{
		const auto values = RE::ActorValue::GetSingleton();
		if (!values || !values->actionPoints) {
			return;
		}
		// What was spent is a negative modifier. Never give back more than that.
		const auto spent = -a_attacker.GetModifier(RE::ACTOR_VALUE_MODIFIER::kDamage, *values->actionPoints);
		if (const auto refill = CriticalEffects::Refill(spent, settings.actionPoints); refill > 0.0f) {
			a_attacker.ModActorValue(RE::ACTOR_VALUE_MODIFIER::kDamage, *values->actionPoints, refill);
		}
	}

	void Suppress(RE::Actor& a_target, RE::Actor& a_attacker)
	{
		const auto processes = RE::ProcessLists::GetSingleton();
		if (!processes || settings.suppressSeconds <= 0.0f) {
			return;
		}
		const auto now = RE::AITimer::fTimer();
		const auto center = a_target.GetPosition();
		const auto radius = settings.suppressRadius * UNITS_PER_METER;
		processes->ForEachHighActor([&](RE::Actor* a_actor) {
			if (a_actor->combatController && !a_actor->IsDead(false) && a_actor->GetPosition().GetDistance(center) <= radius && a_actor->GetHostileToActor(&a_attacker)) {
				if (suppressed.Start(ControllerOf(*a_actor), now, settings.suppressSeconds) && settings.logCriticals) {
					REX::INFO("suppressed {:08X}", a_actor->GetFormID());
				}
			}
			return RE::BSContainer::ForEachResult::kContinue;
		});
	}

	// The finished hit, about to take effect on its target. Once for each pellet.
	struct TakeHit
	{
		static void Hook(RE::Actor* a_target, RE::HitData* a_hit)
		{
			const auto weapon = a_hit->flags.any(HitFlag::kCritical) ? WeaponOf(*a_hit) : nullptr;
			const auto attacker = weapon ? a_hit->aggressor.get() : nullptr;
			if (!attacker || attacker.get() == a_target || !settings.AppliesTo(attacker.get() == RE::PlayerCharacter::GetSingleton()) ||
			    IsVATS(*a_hit, attacker.get()) || IsBash(*a_hit, DataOf(*a_hit, *weapon))) {
				original(a_target, a_hit);
				return;
			}
			const auto& data = DataOf(*a_hit, *weapon);
			const auto  type = TypeOf(*a_hit, *weapon, data);
			const auto  effect = settings.EffectOf(type);
			if (settings.logCriticals && logged.Start(a_target->GetFormID(), RE::AITimer::fTimer(), 0.05f)) {
				REX::INFO("critical hit: {:08X} on {:08X} with {} [{:08X}], type {}", attacker->GetFormID(), a_target->GetFormID(), RE::TESFullName::GetFullName(*weapon), weapon->GetFormID(), type);
			}

			switch (effect) {
			case Settings::Effect::ActionPoints:
				RefillActionPoints(*attacker);
				break;
			case Settings::Effect::Stagger:
				Stagger(*a_target, *a_hit);
				break;
			case Settings::Effect::LimbDamage:
				a_hit->targetedLimbDamage += CriticalEffects::LimbDamage(settings.limbDamage, Pellets(data));
				break;
			case Settings::Effect::Suppress:
				Suppress(*a_target, *attacker);
				break;
			case Settings::Effect::None:
				break;
			}
			original(a_target, a_hit);
		}

		static float Pellets(const RE::TESObjectWEAP::InstanceData& a_data)
		{
			return a_data.rangedData ? static_cast<float>(a_data.rangedData->numProjectiles) : 1.0f;
		}

		static void Stagger(const RE::Actor& a_target, RE::HitData& a_hit)
		{
			const auto now = RE::AITimer::fTimer();
			const auto key = a_target.GetFormID();
			if (settings.stagger < 1.0f || staggered.Left(key, now) > 0.0f || ResistsStagger(a_target)) {
				return;
			}
			staggered.Start(key, now, settings.staggerCooldown);
			const auto strength = std::clamp(static_cast<std::int32_t>(settings.stagger), 1, static_cast<std::int32_t>(RE::STAGGER_MAGNITUDE::kMagnitudeMax));
			a_hit.stagger = static_cast<RE::STAGGER_MAGNITUDE>(std::max(strength, static_cast<std::int32_t>(a_hit.stagger.underlying())));
		}

		static inline void (*original)(RE::Actor*, RE::HitData*){ nullptr };
	};

	// Once everyone is down, nobody can be hit. So shots that pass close to a suppressed enemy keep them down.
	struct FireWeapon
	{
		static void Hook(const RE::BGSObjectInstanceT<RE::TESObjectWEAP>& a_weapon, RE::TESObjectREFR* a_shooter, std::uint32_t a_index, RE::TESAmmo* a_ammo, RE::AlchemyItem* a_poison)
		{
			original(a_weapon, a_shooter, a_index, a_ammo, a_poison);

			const auto player = RE::PlayerCharacter::GetSingleton();
			if (!player || a_shooter != player || !a_weapon.object || settings.suppressSeconds <= 0.0f) {
				return;
			}
			const auto family = familyByGun.find(a_weapon.object->GetFormID());
			if (family != familyByGun.end() && settings.EffectOf(family->second) == Settings::Effect::Suppress) {
				KeepDown(*player);
			}
		}

		static void KeepDown(RE::PlayerCharacter& a_player)
		{
			const auto processes = RE::ProcessLists::GetSingleton();
			if (!processes) {
				return;
			}
			const auto   now = RE::AITimer::fTimer();
			RE::NiPoint3 origin;
			RE::NiPoint3 direction;
			a_player.GetEyeVector(origin, direction, true);
			processes->ForEachHighActor([&](RE::Actor* a_actor) {
				if (suppressed.Left(ControllerOf(*a_actor), now) > 0.0f) {
					const auto  feet = a_actor->GetPosition();
					const float chest = 1.0f * UNITS_PER_METER;
					const auto  distance = Rule::DistanceToRay({ feet.x, feet.y, feet.z + chest }, { origin.x, origin.y, origin.z }, { direction.x, direction.y, direction.z });
					if (distance <= settings.suppressNearMiss * UNITS_PER_METER) {
						suppressed.Start(ControllerOf(*a_actor), now, settings.suppressSeconds);
					}
				}
				return RE::BSContainer::ForEachResult::kContinue;
			});
		}

		static inline void (*original)(const RE::BGSObjectInstanceT<RE::TESObjectWEAP>&, RE::TESObjectREFR*, std::uint32_t, RE::TESAmmo*, RE::AlchemyItem*){ nullptr };
	};

	// One enemy's run through the combat AI's tree. Only what is needed here; the library doesn't have it.
	class BehaviorThread
	{
	public:
		float SuppressedFor() const
		{
			const auto context = Read<std::uintptr_t>(address() + 0x158);
			const auto controller = context ? Read<std::uintptr_t>(context + 0x68) : 0;
			return controller ? suppressed.Left(controller, RE::AITimer::fTimer()) : 0.0f;
		}

		// Where the current node keeps its state.
		std::uintptr_t State() const { return Read<std::uintptr_t>(address()) + Read<std::uint32_t>(address() + 0x120); }

		void LeaveNode()
		{
			using func_t = void (*)(BehaviorThread*);
			static REL::Relocation<func_t> func{ REL::ID(1420092) };
			func(this);
		}

	private:
		std::uintptr_t address() const { return reinterpret_cast<std::uintptr_t>(this); }

		template <class T>
		static T Read(std::uintptr_t a_address)
		{
			return *reinterpret_cast<const T*>(a_address);
		}
	};

	struct WaitBehindCover
	{
		static void Hook(void* a_node, BehaviorThread* a_thread)
		{
			if (const auto left = a_thread->SuppressedFor(); left > 0.0f) {
				const auto state = a_thread->State();
				const auto started = *reinterpret_cast<const float*>(state + 0x18);
				auto&      duration = *reinterpret_cast<float*>(state + 0x1C);
				duration = CriticalEffects::CoverDuration(duration, RE::AITimer::fTimer(), started, left);
			}
			original(a_node, a_thread);
		}

		static inline void (*original)(void*, BehaviorThread*){ nullptr };
	};

	// Both ways to attack from cover.
	template <std::uint64_t VTABLE>
	struct AttackFromCover
	{
		static void Hook(void* a_node, BehaviorThread* a_thread)
		{
			if (a_thread->SuppressedFor() > 0.0f) {
				a_thread->LeaveNode();
				return;
			}
			original(a_node, a_thread);
		}

		static inline void (*original)(void*, BehaviorThread*){ nullptr };
	};

	// Set when the player lands a critical hit, until the marker for that hit is shown.
	std::atomic<bool> criticalMarker{ false };

	// In place of the text for a critical hit. The game asks for the hit marker right after it.
	struct CriticalText
	{
		static void Hook(const char*, const char*, bool, bool) { criticalMarker = true; }

		static inline void (*original)(const char*, const char*, bool, bool){ nullptr };
	};

	// The HUD's hit marker is asked to show itself.
	struct HitMarker
	{
		static bool Hook(RE::HUDComponentBase* a_marker, const void* a_event)
		{
			const bool shown = original(a_marker, a_event);
			if (shown) {
				using namespace std::chrono_literals;
				static std::chrono::steady_clock::time_point until;

				// Normal hits right after a critical one would hide it, in automatic fire or among the pellets of a blast.
				const auto now = std::chrono::steady_clock::now();
				const bool critical = criticalMarker.exchange(false);
				if (critical) {
					if (now >= until) {
						RE::UIUtils::PlayMenuSound("UISneakAttack");  // the sound that came with the text
					}
					until = now + 400ms;
				}
				SetLook(*a_marker, now < until);
			}
			return shown;
		}

		static void SetLook(RE::HUDComponentBase& a_marker, bool a_critical)
		{
			// How the marker looked before, to restore it. A new HUD brings a new marker.
			static const RE::HUDComponentBase* changed{ nullptr };
			static RE::HUDColorTypes           colorType{};
			static double                      scaleX{ 1.0 };
			static double                      scaleY{ 1.0 };

			if (a_critical) {
				if (changed != &a_marker) {
					changed = &a_marker;
					colorType = a_marker.HUDColorType.get();
					scaleX = Number(a_marker, "scaleX");
					scaleY = Number(a_marker, "scaleY");
				}
				const auto color = settings.markerColor;
				a_marker.CreateAndSetFiltersToColor(static_cast<std::uint8_t>(color >> 16), static_cast<std::uint8_t>(color >> 8), static_cast<std::uint8_t>(color), 1.0f);
				Scale(a_marker, scaleX * settings.markerScale, scaleY * settings.markerScale);
			} else if (changed == &a_marker) {
				changed = nullptr;
				a_marker.CreateAndSetFiltersToHUD(colorType);
				Scale(a_marker, scaleX, scaleY);
			}
		}

		static double Number(const RE::HUDComponentBase& a_marker, const char* a_name)
		{
			Scaleform::GFx::Value value;
			return a_marker.GetMember(a_name, &value) && value.IsNumber() ? value.GetNumber() : 1.0;
		}

		static void Scale(RE::HUDComponentBase& a_marker, double a_x, double a_y)
		{
			a_marker.SetMember("scaleX", a_x);
			a_marker.SetMember("scaleY", a_y);
		}

		static inline bool (*original)(RE::HUDComponentBase*, const void*){ nullptr };
	};

	// A call in Fallout4.exe, by Address Library id and offset, and the function it must go to.
	struct Call
	{
		std::uint64_t  function;
		std::ptrdiff_t offset;
		std::uint64_t  target;

		std::uintptr_t Address() const { return REL::ID(function).address() + offset; }

		bool AsExpected() const
		{
			const auto   address = Address();
			std::int32_t distance = 0;
			std::memcpy(&distance, reinterpret_cast<const void*>(address + 1), sizeof(distance));
			if (*reinterpret_cast<const std::uint8_t*>(address) == 0xE8 && address + 5 + distance == REL::ID(target).address()) {
				return true;
			}
			REX::ERROR("the call at {:X} is not as expected; another plugin may have changed it", address);
			return false;
		}

		template <class H>
		void Install() const
		{
			H::original = reinterpret_cast<decltype(H::original)>(REL::ID(target).address());
			REL::GetTrampoline().write_call<5>(Address(), H::Hook);
		}
	};

	constexpr std::uint64_t PROJECTILE_HIT{ 1327603 };
	constexpr std::uint64_t MELEE_HIT{ 1330650 };
	constexpr std::uint64_t EXPLOSION_HIT{ 568163 };
	constexpr std::uint64_t CRITICAL_HIT{ 470088 };

	constexpr std::array CRITICAL_CALLS{
		Call{ PROJECTILE_HIT, 0x174, CRITICAL_HIT },
		Call{ MELEE_HIT, 0x3A1, CRITICAL_HIT },
		Call{ EXPLOSION_HIT, 0x97, CRITICAL_HIT }
	};
	constexpr Call BASE_CHANCE_CALL{ CRITICAL_HIT, 0xAA, 1133005 };
	constexpr Call RANDOM_CALL{ CRITICAL_HIT, 0x12F, 1025602 };

	constexpr std::uint64_t ACTOR_TASKS{ 1546751 };
	constexpr Call          TAKE_HIT_CALL{ ACTOR_TASKS, 0x921, 881215 };
	constexpr Call          FIRE_CALL{ ACTOR_TASKS, 0x124, 1056037 };

	// A function in a vtable, by the Address Library ids of both.
	struct VirtualFunction
	{
		std::uint64_t vtable;
		std::uint64_t function;
		std::size_t   slot;

		bool AsExpected() const
		{
			const auto entry = reinterpret_cast<const std::uintptr_t*>(REL::ID(vtable).address())[slot];
			if (entry == REL::ID(function).address()) {
				return true;
			}
			REX::ERROR("the vtable {} is not as expected; another plugin may have changed it", vtable);
			return false;
		}

		template <class H>
		void Install() const
		{
			H::original = reinterpret_cast<decltype(H::original)>(REL::ID(function).address());
			REL::Relocation<std::uintptr_t> table{ REL::ID(vtable) };
			table.write_vfunc(slot, H::Hook);
		}
	};

	// Update functions of nodes in the combat AI.
	constexpr VirtualFunction WAIT_BEHIND_COVER{ 802931, 357345, 4 };
	constexpr VirtualFunction ATTACK_FROM_COVER{ 1307125, 105313, 4 };
	constexpr VirtualFunction BLIND_FIRE{ 243213, 544242, 4 };

	constexpr Call            CRITICAL_TEXT_CALL{ 222139, 0xF3, 1163005 };
	constexpr VirtualFunction HIT_MARKER{ 640466, 1369028, 2 };

	void InstallSuppression()
	{
		if (!FIRE_CALL.AsExpected() || !WAIT_BEHIND_COVER.AsExpected() || !ATTACK_FROM_COVER.AsExpected() || !BLIND_FIRE.AsExpected()) {
			REX::ERROR("nobody can be suppressed");
			settings.suppressSeconds = 0.0f;
			return;
		}
		FIRE_CALL.Install<FireWeapon>();
		WAIT_BEHIND_COVER.Install<WaitBehindCover>();
		ATTACK_FROM_COVER.Install<AttackFromCover<ATTACK_FROM_COVER.vtable>>();
		BLIND_FIRE.Install<AttackFromCover<BLIND_FIRE.vtable>>();
	}

	void InstallHitMarker()
	{
		if (!CRITICAL_TEXT_CALL.AsExpected() || !HIT_MARKER.AsExpected()) {
			REX::ERROR("critical hits show the game's text instead of a hit marker");
			return;
		}
		HIT_MARKER.Install<HitMarker>();
		CRITICAL_TEXT_CALL.Install<CriticalText>();
	}

	void InstallHooks()
	{
		const auto expected = [](const Call& a_call) { return a_call.AsExpected(); };
		if (!std::ranges::all_of(CRITICAL_CALLS, expected) || !BASE_CHANCE_CALL.AsExpected() || !RANDOM_CALL.AsExpected() || !TAKE_HIT_CALL.AsExpected()) {
			REX::ERROR("nothing was changed; critical hits work as in the base game");
			return;
		}
		if (settings.suppressSeconds > 0.0f) {
			InstallSuppression();
		}
		if (settings.hitMarker) {
			InstallHitMarker();
		}
		// The inner ones first. Without a current roll they do nothing.
		BASE_CHANCE_CALL.Install<BaseChance>();
		RANDOM_CALL.Install<RandomRoll>();
		TAKE_HIT_CALL.Install<TakeHit>();
		for (const auto& call : CRITICAL_CALLS) {
			call.Install<CriticalHit>();
		}
		REX::INFO("installed");
	}

	void LoadSettings()
	{
		std::ifstream file(INI_FILE, std::ios::binary);
		if (!file) {
			REX::ERROR("{} is missing, so Luck gives no chance of a critical hit", INI_FILE);
		}
		const std::string text{ std::istreambuf_iterator<char>(file), {} };

		std::vector<std::string> problems;
		settings = Settings::Parse(text, problems);
		for (const auto& line : problems) {
			REX::WARN("ignored this line in CriticalHits.ini: {}", line);
		}
	}

	void LoadFamilies(RE::TESDataHandler& a_data)
	{
		std::ifstream file(GunFamilies::FILE_PATH);
		if (!file) {
			REX::ERROR("{} is missing, so every gun counts as \"other\"", GunFamilies::FILE_PATH);
			return;
		}
		for (const auto& entry : GunFamilies::Read(file)) {
			if (!settings.perLuck.contains(entry.family)) {
				REX::WARN("no chance is set for the gun family \"{}\"", entry.family);
				settings.perLuck.emplace(entry.family, settings.PerLuck("other"));
			}
			if (const auto gun = a_data.LookupForm<RE::TESObjectWEAP>(entry.formID, entry.plugin)) {
				familyByGun.insert_or_assign(gun->GetFormID(), entry.family);
			}
		}
		REX::INFO("{} guns have a family", familyByGun.size());
	}

	void LoadBonuses(RE::TESDataHandler& a_data)
	{
		for (const auto& bonus : settings.bonuses) {
			const auto form = a_data.LookupForm(bonus.formID, bonus.plugin);
			if (!form) {
				REX::WARN("{}|{:06X} is not in this game", bonus.plugin, bonus.formID);
			} else if (const auto keyword = form->As<RE::BGSKeyword>()) {
				bonusByKeyword.emplace_back(keyword, bonus.chance);
			} else if (form->Is(RE::ENUM_FORM_ID::kWEAP)) {
				bonusByWeapon[form->GetFormID()] += bonus.chance;
			} else {
				REX::WARN("{}|{:06X} is neither a weapon nor a keyword", bonus.plugin, bonus.formID);
			}
		}
		REX::INFO("extra chance for {} weapons and {} keywords", bonusByWeapon.size(), bonusByKeyword.size());
	}

	void LoadStaggerImmune(RE::TESDataHandler& a_data)
	{
		for (const auto& [plugin, formID] : settings.staggerImmune) {
			const auto form = a_data.LookupForm(formID, plugin);
			if (form && (form->Is(RE::ENUM_FORM_ID::kRACE) || form->Is(RE::ENUM_FORM_ID::kKYWD))) {
				staggerImmune.push_back(form);
			} else {
				REX::WARN("{}|{:06X} is not a race or keyword in this game", plugin, formID);
			}
		}
	}

	void OnMessage(F4SE::MessagingInterface::Message* a_message)
	{
		if (a_message->type == F4SE::MessagingInterface::kPreLoadGame) {
			suppressed.Clear();
			staggered.Clear();
			logged.Clear();
			return;
		}
		if (a_message->type != F4SE::MessagingInterface::kGameDataReady || !a_message->data) {
			return;
		}
		static bool started = false;
		const auto  data = RE::TESDataHandler::GetSingleton();
		if (data && !std::exchange(started, true)) {
			LoadFamilies(*data);
			LoadBonuses(*data);
			LoadStaggerImmune(*data);
			InstallHooks();
		}
	}
}

// F4SE 0.6.23 loads a plugin only if it exports F4SEPlugin_Query as well as F4SEPlugin_Load.
F4SE_PLUGIN_QUERY(const F4SE::QueryInterface* a_f4se, F4SE::PluginInfo* a_info)
{
	a_info->infoVersion = F4SE::PluginInfo::kVersion;
	a_info->name = "CriticalHits";
	a_info->version = 1;
	return !a_f4se->IsEditor() && a_f4se->RuntimeVersion() == F4SE::RUNTIME_1_10_163;
}

F4SE_PLUGIN_LOAD(const F4SE::LoadInterface* a_f4se)
{
	if (a_f4se->IsEditor() || a_f4se->RuntimeVersion() != F4SE::RUNTIME_1_10_163) {
		return false;
	}
	Startup::Init(a_f4se, { .trampoline = true, .trampolineSize = 256 });
	LoadSettings();
	return F4SE::GetMessagingInterface()->RegisterListener(OnMessage);
}
