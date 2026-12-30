#include "HitAmounts.h"
#include "Damage.h"

#include "HitLog.h"
#include "Hook.h"
#include "Rule.h"

#include <SuitParts.h>

#include <algorithm>
#include <array>
#include <atomic>
#include <chrono>
#include <cstring>
#include <format>
#include <mutex>
#include <optional>
#include <span>
#include <string>
#include <utility>
#include <vector>

// How 1.10.163 handles a hit, read from a disassembly of Fallout4.exe:
//   0xFBEA70 builds the hit. It multiplies the damage by the pellet count, applies damage types and their
//            resistances, finds the limb, calls ReduceDamage, then divides by the pellet count again.
//            So the game's armor meets the whole shot, damage types included. The rule splits it into pellets first.
//   0xFBE300 does the same for melee, unarmed and creature attacks, without pellets. It also finds the limb first.
//   0xFBEF10 does it for explosions, which have no limb.
//   0xFBE1D0, 0xFBED90 and 0xFBF0E0 build collisions and some scripted damage. They leave the physical damage at 0,
//            so armor never applies to those. They are only logged.
//   0xE11940 Actor::CheckResistance. Magic effects, such as burning and poison, never become a hit. This returns the
//            share of an effect that gets through, from ArmorCurve and the effect's own resistance. The base game's
//            burning effects use energy resistance.
//   0xE01630 Actor::DoHitMe takes the finished hit. Energy Weapon Calculation Fix replaces the health damage here, with
//            the game's formula, so it undoes the rule.
//   0xFC00B0 ReduceDamage(HitData*, bool). Multiplies the physical damage by ArmorCurve's result.
//   0x65FBE0 ArmorCurve(resistance, damage, rating). Returns the share of the damage that gets through.
//   0xFBFF70 HitData::ApplyDamageTypes(weapon, multiplier). Called by the first three, before the limb is known, and each
//            of them calls ReduceDamage afterwards for the same hit. Calls 0xFC2110 for each of the weapon's damage types.
//   0xFC2110 applies one damage type: ArmorCurve with the target's resistance to it, then the perks for that type, then
//            it adds the result to the health damage. A type that meets physical resistance also goes to the physical
//            damage, so the game's armor counts twice for it.
//            Bonuses for the whole hit, such as difficulty, come between this and ReduceDamage.
//            So while the rule is on, ApplyTypeDetour keeps the armor out of this step and notes what each type adds.
//            ReduceDamageDetour then lets each type meet the armor, and physical types meet it with the main damage.
namespace Damage
{
	static_assert(static_cast<int>(Rule::Part::Torso) == static_cast<int>(DamageThreshold::Part::Torso));
	static_assert(static_cast<int>(Rule::Part::Head) == static_cast<int>(DamageThreshold::Part::Head));
	static_assert(static_cast<int>(Rule::Part::LeftArm) == static_cast<int>(DamageThreshold::Part::LeftArm));
	static_assert(static_cast<int>(Rule::Part::RightArm) == static_cast<int>(DamageThreshold::Part::RightArm));
	static_assert(static_cast<int>(Rule::Part::LeftLeg) == static_cast<int>(DamageThreshold::Part::LeftLeg));
	static_assert(static_cast<int>(Rule::Part::RightLeg) == static_cast<int>(DamageThreshold::Part::RightLeg));
	static_assert(static_cast<int>(Rule::Part::WholeBody) == static_cast<int>(DamageThreshold::Part::WholeBody));
	static_assert(static_cast<int>(Rule::Kind::Physical) == static_cast<int>(DamageThreshold::Kind::Physical));
	static_assert(static_cast<int>(Rule::Kind::Energy) == static_cast<int>(DamageThreshold::Kind::Energy));
	static_assert(static_cast<int>(Rule::Kind::Fire) == static_cast<int>(DamageThreshold::Kind::Fire));
	static_assert(static_cast<int>(Rule::Kind::Cold) == static_cast<int>(DamageThreshold::Kind::Cold));
	static_assert(static_cast<int>(Rule::Kind::Electric) == static_cast<int>(DamageThreshold::Kind::Electric));

	namespace
	{
		using HitFlag = RE::HitData::Flag;

		using Effect = RE::EffectSetting::EffectSettingData::Flag;

		constexpr std::uint32_t SLOT_COUNT = 32;

		// What a target has against each kind of damage when it is hit.
		struct Defense
		{
			std::array<Rule::Piece, SLOT_COUNT> pieces;
			std::uint32_t                       count{ 0 };
			Rule::Ratings                       resistances;  // the target's totals, as the game sees them

			std::span<const Rule::Piece> Worn() const { return { pieces.data(), count }; }
		};

		// How one kind of damage meets the target's armor.
		struct Step
		{
			bool            ran{ false };
			float           raw{ 0.0f };
			float           resistance{ 0.0f };
			float           usedResistance{ 0.0f };  // after perks and armor penetration
			Rule::Threshold threshold;
			Rule::Modifiers modifiers;
			float           hitsPerSecond{ 1.0f };  // more than 1 for a spray, whose hits share one threshold for a second
			std::uint32_t   pellets{ 1 };           // each meets the threshold on its own; raw is all of them

			float gameShare{ 1.0f };
			float ruleShare{ 1.0f };
		};

		// The hit ReduceDamage is working on, on this thread.
		struct Work
		{
			RE::HitData*                       hit{ nullptr };
			RE::Actor*                         target{ nullptr };
			Rule::Part                         part{ Rule::Part::Torso };
			bool                               record{ false };
			Defense                            defense;
			std::array<Step, Rule::KIND_COUNT> steps;
		};

		// The hit ApplyDamageTypes worked on last, on this thread. ReduceDamage gets the same hit next.
		struct Typed
		{
			const RE::HitData* hit{ nullptr };
			bool               open{ false };  // still in ApplyDamageTypes
			Rule::TypedDamage  damage;

			// for the log
			struct Seen
			{
				float raw{ 0.0f };   // before armor and bonuses
				float game{ 0.0f };  // what the game's armor would leave of that
				float used{ 0.0f };  // the resistance the game used
			};
			std::array<Seen, Rule::KIND_COUNT> seen{};
		};

		// One damage type meeting the game's armor, on this thread.
		struct TypeCurve
		{
			bool  ran{ false };
			float raw{ 0.0f };
			float gameShare{ 1.0f };
			float used{ 0.0f };
			float share{ 1.0f };  // what the game got to see
		};

		// The magic effect CheckResistance is working on, on this thread.
		struct EffectWork
		{
			const RE::Actor*      target{ nullptr };
			const RE::MagicItem*  item{ nullptr };
			const RE::EffectItem* effect{ nullptr };
		};

		Settings settings;

		// Other plugins add to this while the game starts, and hits on worker threads read it.
		std::array<DamageThreshold::Modifier, 8> modifiers{};
		std::atomic<std::size_t>                 modifierCount{ 0 };
		std::array<DamageThreshold::Observer, 8> observers{};
		std::atomic<std::size_t>                 observerCount{ 0 };

		thread_local Work*             current{ nullptr };
		thread_local const EffectWork* currentEffect{ nullptr };
		thread_local Typed             typed;
		thread_local TypeCurve*        currentType{ nullptr };

		// What 0xFC2110 gets from its callers.
		struct TypeTarget
		{
			RE::Actor**  target;
			float*       mult;
			RE::HitData* hit;
			RE::Actor**  aggressor;
		};

		void (*OriginalReduceDamage)(RE::HitData*, bool){ nullptr };
		float (*OriginalArmorCurve)(RE::ActorValueInfo*, float, float){ nullptr };
		void (*OriginalApplyTypes)(RE::HitData*, const void*, float){ nullptr };
		std::uint32_t (*OriginalApplyType)(TypeTarget*, RE::TESForm*, std::uint32_t){ nullptr };
		void (*OriginalDoHitMe)(RE::Actor*, RE::HitData*){ nullptr };
		float (*OriginalCheckResistance)(RE::MagicTarget*, RE::MagicItem*, RE::EffectItem*, RE::TESBoundObject*){ nullptr };

		std::atomic<bool> loggedArmorFault{ false };

		// Form ID of the first protection keyword of our suits, 0 if there are none. See SuitParts.h.
		std::atomic<std::uint32_t> suitKeywords{ 0 };

		// What explosions put on their targets, sorted. Filled once, before foundExplosions is set, and only read after that.
		std::vector<const RE::MagicItem*> explosionEffects;
		std::atomic<bool>                 foundExplosions{ false };

		// The resistance each kind of damage meets, in the order of Rule::Kind.
		using Resistances = std::array<RE::ActorValueInfo*, Rule::KIND_COUNT>;

		Resistances GetResistances()
		{
			const auto* values = RE::ActorValue::GetSingleton();
			if (!values) {
				return {};
			}
			return { values->damageResistance, values->energyResistance, values->fireResistance, values->frostResistance, values->electricalResistance };
		}

		// Nothing for poison, radiation and anything unknown. Those keep the game's formula.
		std::optional<Rule::Kind> KindOf(const Resistances& a_resistances, const RE::ActorValueInfo* a_resistance)
		{
			const auto found = std::ranges::find(a_resistances, a_resistance);
			if (!a_resistance || found == a_resistances.end()) {
				return std::nullopt;
			}
			return static_cast<Rule::Kind>(found - a_resistances.begin());
		}

		const RE::ActorValueInfo* ResistanceTo(const RE::TESForm* a_type)
		{
			return a_type && a_type->GetFormType() == RE::ENUM_FORM_ID::kDMGT ? static_cast<const RE::BGSDamageType*>(a_type)->data.resistance : nullptr;
		}

		// Hits run on worker threads while an actor may be changing clothes, so a stale entry must not crash the
		// game. That includes the list itself, so it is only looked at and never held: counting a reference would write to
		// memory that may be gone, and the last one to let go deletes the list. False if something changed meanwhile.
		// No C++ objects with destructors here: MSVC doesn't allow them next to __try.
		bool ReadArmor(const RE::Actor& a_actor, const Resistances& a_resistances, Defense& a_defense)
		{
			const RE::TESForm*  seen[SLOT_COUNT]{};
			const std::uint32_t firstKeyword = suitKeywords.load(std::memory_order_relaxed);

			__try {
				const auto* biped = a_actor.biped.get();
				if (!biped) {
					return true;
				}
				for (std::uint32_t slot = 0; slot < SLOT_COUNT; ++slot) {
					const auto& entry = biped->object[slot].parent;
					if (!entry.object || entry.object->GetFormType() != RE::ENUM_FORM_ID::kARMO) {
						continue;
					}

					// one piece can fill several slots
					std::uint32_t i = 0;
					while (i < a_defense.count && seen[i] != entry.object) {
						++i;
					}
					auto& piece = a_defense.pieces[i];
					if (i == a_defense.count) {
						const auto* armor = static_cast<const RE::TESObjectARMO*>(entry.object);
						const auto* instance = static_cast<const RE::TESObjectARMO::InstanceData*>(entry.instanceData.get());
						const auto* data = instance ? instance : &armor->armorData;
						seen[i] = entry.object;
						piece.ratings[Rule::Kind::Physical] = static_cast<float>(data->rating);
						if (data->damageTypes) {
							for (const auto& type : *data->damageTypes) {
								const auto* resistance = ResistanceTo(type.first);
								for (std::size_t kind = 1; resistance && kind < Rule::KIND_COUNT; ++kind) {
									if (a_resistances[kind] == resistance) {
										piece.ratings.values[kind] += static_cast<float>(type.second.i);
									}
								}
							}
						}
						piece.byPart = SuitParts::ReadProtection(SuitParts::KeywordsOf(*armor, instance), firstKeyword, piece.physical);
						++a_defense.count;

						// the compiler must read these again
						std::atomic_signal_fence(std::memory_order_seq_cst);
						if (entry.object != seen[i] || entry.instanceData.get() != instance) {
							return false;
						}
					}
					piece.slots |= 1u << slot;
				}
				std::atomic_signal_fence(std::memory_order_seq_cst);
				if (a_actor.biped.get() != biped) {
					return false;
				}
			} __except (1) {  // EXCEPTION_EXECUTE_HANDLER
				return false;
			}
			return true;
		}

		Defense DefenseOf(const RE::Actor& a_actor, const Resistances& a_resistances)
		{
			Defense defense;
			for (std::size_t i = 0; i < Rule::KIND_COUNT; ++i) {
				if (a_resistances[i]) {
					defense.resistances.values[i] = a_actor.GetActorValue(*a_resistances[i]);
				}
			}

			// a change of clothes is over in a moment
			for (int attempt = 0; attempt < 3; ++attempt) {
				defense.pieces = {};
				defense.count = 0;
				if (ReadArmor(a_actor, a_resistances, defense)) {
					return defense;
				}
			}

			defense.pieces = {};
			defense.count = 0;
			Rule::Ratings bases;
			for (std::size_t i = 0; i < Rule::KIND_COUNT; ++i) {
				if (a_resistances[i]) {
					bases.values[i] = a_actor.GetBaseActorValue(*a_resistances[i]);
				}
			}
			defense.resistances = Rule::WithoutArmor(defense.resistances, bases);
			if (!loggedArmorFault.exchange(true)) {
				REX::WARN("could not read the armor on {:08X}; that hit met only the target's own resistance", a_actor.GetFormID());
			}
			return defense;
		}

		Rule::Modifiers ModifiersFor(const DamageThreshold::Shot& a_shot)
		{
			DamageThreshold::Modifiers result;
			const auto                 count = modifierCount.load(std::memory_order_acquire);
			for (std::size_t i = 0; i < count; ++i) {
				modifiers[i](a_shot, result);
			}
			return Rule::Cleaned({ result.damageMult, result.thresholdMult, result.thresholdReduction });
		}

		const RE::TESObjectWEAP* WeaponOf(const RE::HitData& a_hit)
		{
			const auto* form = a_hit.weapon.object;
			return form && form->Is(RE::ENUM_FORM_ID::kWEAP) ? static_cast<const RE::TESObjectWEAP*>(form) : nullptr;
		}

		const RE::TESObjectWEAP::InstanceData& DataOf(const RE::HitData& a_hit, const RE::TESObjectWEAP& a_weapon)
		{
			const auto* instance = static_cast<const RE::TESObjectWEAP::InstanceData*>(a_hit.weapon.instanceData.get());
			return instance ? *instance : a_weapon.weaponData;
		}

		// Nothing for explosions, melee and bashes.
		const RE::TESObjectWEAP* FiredFrom(const RE::HitData& a_hit)
		{
			return a_hit.flags.any(HitFlag::kExplosion, HitFlag::kMeleeAttack, HitFlag::kBash) ? nullptr : WeaponOf(a_hit);
		}

		// The count the game multiplied this shot's damage by.
		std::uint32_t PelletsIn(const RE::HitData& a_hit)
		{
			const auto* weapon = FiredFrom(a_hit);
			if (!weapon) {
				return 1;
			}
			const auto* ranged = DataOf(a_hit, *weapon).rangedData;
			if (!ranged) {
				ranged = weapon->weaponData.rangedData;
			}
			return ranged ? std::max<std::uint32_t>(static_cast<std::uint8_t>(ranged->numProjectiles), 1) : 1;
		}

		// 1 for anything but a stream of fire, cryo or the like.
		float HitsPerSecond(const RE::HitData& a_hit)
		{
			const auto* weapon = FiredFrom(a_hit);
			if (!weapon) {
				return 1.0f;
			}
			const auto& data = DataOf(a_hit, *weapon);
			const auto* projectile = data.rangedData ? data.rangedData->overrideProjectile : nullptr;
			if (!projectile && a_hit.ammo) {
				projectile = a_hit.ammo->data.projectile;
			}
			const auto spray = static_cast<std::uint32_t>(RE::BGSProjectile::BGSProjectileFlags::kMotionFlamethrower);
			return projectile && (projectile->data.flags & spray) ? Rule::SPRAY_HITS_PER_SECOND : 1.0f;
		}

		Step Measure(const Work& a_work, Rule::Kind a_kind, float a_raw, float a_usedResistance, float a_gameShare)
		{
			Step step;
			step.ran = true;
			step.raw = a_raw;
			step.resistance = a_work.defense.resistances[a_kind];
			step.usedResistance = a_usedResistance;
			step.gameShare = a_gameShare;
			step.threshold = Rule::ThresholdOf(a_work.defense.Worn(), a_work.defense.resistances, a_work.part, a_kind);
			step.modifiers = ModifiersFor({ a_work.hit, a_work.hit->ammo, a_work.target, static_cast<DamageThreshold::Kind>(a_kind), static_cast<DamageThreshold::Part>(a_work.part), a_raw, step.threshold.Total() });
			step.hitsPerSecond = HitsPerSecond(*a_work.hit);
			step.pellets = PelletsIn(*a_work.hit);
			step.ruleShare = Rule::Through(Rule::Together(a_raw, step.hitsPerSecond, step.pellets), step.threshold.Total(), step.modifiers, settings.minimumDamage);
			return step;
		}

		const char* SourceOf(const RE::HitData& a_hit)
		{
			if (a_hit.flags.any(HitFlag::kExplosion)) {
				return "explosion";
			}
			if (a_hit.flags.any(HitFlag::kBash)) {
				return "bash";
			}
			const auto* weapon = WeaponOf(a_hit);
			if (!weapon) {
				return "other";
			}
			return a_hit.flags.any(HitFlag::kMeleeAttack) || DataOf(a_hit, *weapon).type != RE::WEAPON_TYPE::kGun ? "melee" : "gun";
		}

		// the game also builds hits to estimate damage, which would flood the log
		bool IsReal(const RE::HitData& a_hit)
		{
			return !a_hit.flags.any(HitFlag::kPredictDamage, HitFlag::kPredictBaseDamage);
		}

		std::string Describe(const RE::TESForm* a_form)
		{
			if (!a_form) {
				return "-";
			}
			std::string name(RE::TESFullName::GetFullName(*a_form));
			std::ranges::replace_if(name, [](char c) { return c == '\t' || c == '\n' || c == '\r'; }, ' ');
			return std::format("{} [{:08X}]", name, a_form->GetFormID());
		}

		std::string Describe(const RE::Actor* a_actor)
		{
			if (!a_actor) {
				return "-";
			}
			return std::format("{} ref {:08X}", Describe(static_cast<const RE::TESForm*>(a_actor->GetObjectReference())), a_actor->GetFormID());
		}

		std::string Describe(Rule::Kind a_kind, const Step& a_step)
		{
			return std::format("{}\t{:.2f}\t{:.1f}\t{:.1f}\t{:.1f}\t{:.1f}\t{:.2f}\t{:.2f}\t{:.1f}\t{:.3f}\t{:.3f}\t{:.1f}\t{}",
				Rule::Name(a_kind),
				a_step.raw,
				a_step.resistance,
				a_step.usedResistance,
				a_step.threshold.armor,
				a_step.threshold.natural,
				a_step.modifiers.damageMult,
				a_step.modifiers.thresholdMult,
				a_step.modifiers.thresholdReduction,
				a_step.gameShare,
				a_step.ruleShare,
				a_step.hitsPerSecond,
				a_step.pellets);
		}

		void Record(const Work& a_work, float a_physicalBefore, float a_typedByGame)
		{
			const auto& hit = *a_work.hit;
			const auto  aggressor = hit.aggressor.get();
			const auto* weapon = WeaponOf(hit);
			const auto* data = weapon ? &DataOf(hit, *weapon) : nullptr;
			const auto* ranged = data ? data->rangedData : nullptr;
			const auto* id = static_cast<const void*>(a_work.hit);

			// written in one go, so that lines from other threads don't end up in between
			auto lines = std::format(
				"armor\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{:.1f}\t{}\t{}\t{}\t{:08X}\t{}\t{:.2f}\t{:.2f}\t{:.2f}\t{:.2f}\t{:.2f}\t{}",
				id,
				SourceOf(hit),
				Describe(aggressor.get()),
				Describe(a_work.target),
				Describe(weapon),
				data ? data->attackDamage : 0,
				Describe(hit.ammo),
				hit.ammo ? hit.ammo->data.damage : 0.0f,
				ranged ? static_cast<int>(ranged->numProjectiles) : 1,
				Rule::Name(a_work.part),
				static_cast<std::int32_t>(hit.damageLimb.underlying()),
				hit.flags.underlying(),
				settings.applyRule ? 1 : 0,
				a_physicalBefore,
				a_typedByGame,
				hit.resistedTypedDamage,
				hit.physicalDamage,
				hit.healthDamage,
				std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now().time_since_epoch()).count());
			for (std::size_t i = 0; i < Rule::KIND_COUNT; ++i) {
				if (a_work.steps[i].ran) {
					lines += std::format("\nstep\t{}\t{}", id, Describe(static_cast<Rule::Kind>(i), a_work.steps[i]));
				}
			}
			HitLog::Write(lines);
		}

		// Some explosions, such as pulse and plasma grenades, do their damage through an effect.
		bool IsFromExplosion(const RE::MagicItem* a_item)
		{
			return foundExplosions.load(std::memory_order_acquire) && std::ranges::binary_search(explosionEffects, a_item);
		}

		// Burning and other effects that last. The rule meets the whole effect once, and every second of it gets the same share.
		float EffectShare(const EffectWork& a_work, Rule::Kind a_kind, float a_magnitude, float a_rating, float a_gameShare)
		{
			const auto& setting = a_work.effect->effectSetting->data;
			const auto  seconds = a_work.effect->data.duration;
			const bool  everySecond = !setting.flags.any(Effect::kRecover, Effect::kNoDuration);
			const auto  defense = DefenseOf(*a_work.target, GetResistances());

			Step step;
			step.raw = Rule::TotalDamage(a_magnitude, seconds, everySecond);
			step.resistance = defense.resistances[a_kind];
			step.usedResistance = a_rating;
			step.gameShare = a_gameShare;
			const bool lasts = everySecond && seconds > 1;
			const auto part = !lasts && IsFromExplosion(a_work.item) ? Rule::Part::WholeBody : Rule::Part::LeastCovered;
			step.threshold = Rule::ThresholdOf(defense.Worn(), defense.resistances, part, a_kind);
			step.ruleShare = Rule::Through(step.raw, step.threshold.Total(), settings.minimumDamage);

			if (settings.logHits) {
				HitLog::Write(std::format("effect\t{}\t{}\t{}\t{:.2f}\t{}\t{}\t{}\t{}",
					Describe(a_work.target),
					Describe(static_cast<const RE::TESForm*>(a_work.item)),
					Describe(static_cast<const RE::TESForm*>(a_work.effect->effectSetting)),
					a_magnitude,
					everySecond ? seconds : 0,
					settings.applyRule ? 1 : 0,
					Describe(a_kind, step),
					Rule::Name(part)));
			}
			return step.ruleShare;
		}

		float ArmorCurveDetour(RE::ActorValueInfo* a_resistance, float a_damage, float a_rating)
		{
			const auto gameShare = OriginalArmorCurve(a_resistance, a_damage, a_rating);
			if (auto* const type = std::exchange(currentType, nullptr)) {
				const bool ours = settings.applyRule && KindOf(GetResistances(), a_resistance);
				*type = { true, a_damage, gameShare, a_rating, ours ? 1.0f : gameShare };
				return type->share;
			}
			if ((!current && !currentEffect) || a_damage <= 0.0f) {
				return gameShare;
			}

			const auto kind = KindOf(GetResistances(), a_resistance);
			if (!kind) {
				return gameShare;
			}

			float ruleShare = gameShare;
			if (currentEffect) {
				ruleShare = EffectShare(*currentEffect, *kind, a_damage, a_rating, gameShare);
			} else if (*kind == Rule::Kind::Physical) {
				auto& step = current->steps[0];
				step = Measure(*current, *kind, a_damage, a_rating, gameShare);
				ruleShare = step.ruleShare;
			}
			return settings.applyRule ? ruleShare : gameShare;
		}

		void ApplyTypesDetour(RE::HitData* a_hit, const void* a_weapon, float a_mult)
		{
			typed = {};
			typed.hit = a_hit;
			typed.open = true;
			OriginalApplyTypes(a_hit, a_weapon, a_mult);
			typed.open = false;
		}

		std::uint32_t ApplyTypeDetour(TypeTarget* a_target, RE::TESForm* a_type, std::uint32_t a_amount)
		{
			// the game also calls this for lists that never meet ReduceDamage; those keep the game's formula
			if (!typed.open || typed.hit != a_target->hit) {
				return OriginalApplyType(a_target, a_type, a_amount);
			}

			const auto* resistance = ResistanceTo(a_type);
			const auto  before = a_target->hit->healthDamage;

			// A damage type can cast a spell, which may hit someone in turn on this thread.
			auto       ours = std::exchange(typed, {});
			TypeCurve  curve;
			const auto outer = std::exchange(currentType, resistance && *a_target->target && a_amount != 0 ? &curve : nullptr);
			const auto result = OriginalApplyType(a_target, a_type, a_amount);
			currentType = outer;
			typed = ours;

			const auto added = a_target->hit->healthDamage - before;
			const auto kind = KindOf(GetResistances(), resistance);
			if (kind == Rule::Kind::Physical) {
				return result;  // it is in the hit's physical damage now
			}
			if (kind && curve.ran) {
				auto& seen = typed.seen[static_cast<std::size_t>(*kind)];
				seen.raw += curve.raw;
				seen.game += curve.raw * curve.gameShare;
				seen.used = curve.used;
			}
			typed.damage.Add(kind, HitAmounts::BeforeArmor(added, curve.share, curve.raw), added);
			return result;
		}

		// Lets the typed damage meet the armor on the part that was hit. Poison and radiation keep the game's result.
		// Returns the typed damage as the game's armor would have left it.
		float MeetTyped(Work& a_work, const Typed& a_typed)
		{
			auto&      hit = *a_work.hit;
			const auto sum = hit.healthDamage - hit.physicalDamage;
			auto       byGame = sum;
			for (std::size_t i = 0; i < Rule::KIND_COUNT; ++i) {
				const auto kind = static_cast<Rule::Kind>(i);
				const auto raw = a_typed.damage.BeforeArmor(kind, sum);
				if (raw <= 0.0f) {
					continue;
				}
				const auto& seen = a_typed.seen[i];
				auto&       step = a_work.steps[i];
				step = Measure(a_work, kind, raw, seen.used, HitAmounts::GameShare(seen.game, seen.raw));
				if (settings.applyRule) {
					const auto stopped = HitAmounts::Stopped(raw, step.ruleShare);
					hit.healthDamage -= stopped;
					hit.resistedTypedDamage += stopped;
					byGame -= HitAmounts::Stopped(raw, step.gameShare);
				}
			}
			return byGame;
		}

		// Tells other plugins how the hit turned out. The numbers come from the rule, because the hit's own damage
		// also holds bonuses and poison.
		void Notify(const Work& a_work)
		{
			const auto count = observerCount.load(std::memory_order_acquire);
			if (count == 0 || !settings.applyRule || !IsReal(*a_work.hit)) {
				return;
			}

			std::array<DamageThreshold::Outcome, Rule::KIND_COUNT> outcomes;
			std::uint32_t                                          used = 0;
			for (std::size_t i = 0; i < Rule::KIND_COUNT; ++i) {
				const auto& step = a_work.steps[i];
				if (step.ran && step.raw > 0.0f) {
					// in all, so that it compares with the damage of the whole shot
					const auto times = HitAmounts::ThresholdCount(step.pellets, step.hitsPerSecond);
					const auto threshold = step.threshold.Total();
					outcomes[used++] = { static_cast<DamageThreshold::Kind>(i), step.raw * step.modifiers.damageMult, threshold * times, Rule::Met(threshold, step.modifiers) * times, step.raw * step.ruleShare };
				}
			}
			if (used == 0) {
				return;
			}
			const DamageThreshold::Result result{ a_work.hit, a_work.target, static_cast<DamageThreshold::Part>(a_work.part), outcomes.data(), used, settings.minimumDamage };
			for (std::size_t i = 0; i < count; ++i) {
				observers[i](result);
			}
		}

		void ReduceDamageDetour(RE::HitData* a_hit, bool a_onlyPhysical)
		{
			const auto outerEffect = std::exchange(currentEffect, nullptr);
			const auto noted = std::exchange(typed, {});
			const auto target = a_hit->target.get();
			if (!target) {
				const auto outer = std::exchange(current, nullptr);
				OriginalReduceDamage(a_hit, a_onlyPhysical);
				current = outer;
				currentEffect = outerEffect;
				return;
			}

			const auto resistances = GetResistances();

			Work work;
			work.hit = a_hit;
			work.target = target.get();
			work.part = a_hit->flags.any(HitFlag::kExplosion) ? Rule::Part::WholeBody : Rule::PartFromLimb(a_hit->damageLimb.underlying());
			work.record = settings.logHits && IsReal(*a_hit);
			work.defense = DefenseOf(*work.target, resistances);

			const auto physicalBefore = a_hit->physicalDamage;
			const auto healthBefore = a_hit->healthDamage;

			const auto typedByGame = noted.hit == a_hit ? MeetTyped(work, noted) : healthBefore - physicalBefore;

			const auto outer = std::exchange(current, &work);
			OriginalReduceDamage(a_hit, a_onlyPhysical);
			current = outer;
			currentEffect = outerEffect;

			// the rule can let something through where the game's armor stopped everything
			if (work.record && (healthBefore > 0.0f || a_hit->healthDamage > 0.0f)) {
				Record(work, physicalBefore, typedByGame);
			}
			Notify(work);
		}

		float CheckResistanceDetour(RE::MagicTarget* a_target, RE::MagicItem* a_item, RE::EffectItem* a_effect, RE::TESBoundObject* a_source)
		{
			// only actors have this version of the function
			const EffectWork work{ a_target ? static_cast<const RE::Actor*>(a_target) : nullptr, a_item, a_effect };
			const bool       usable = work.target && a_item && a_effect && a_effect->effectSetting;

			const auto outerEffect = std::exchange(currentEffect, usable ? &work : nullptr);
			const auto outer = std::exchange(current, nullptr);
			const auto outerType = std::exchange(currentType, nullptr);
			const auto share = OriginalCheckResistance(a_target, a_item, a_effect, a_source);
			current = outer;
			currentType = outerType;
			currentEffect = outerEffect;
			return share;
		}

		// The damage the target really takes. Other plugins may have changed the hit after the armor step.
		void DoHitMeDetour(RE::Actor* a_target, RE::HitData* a_hit)
		{
			if (settings.logHits && a_hit && a_hit->healthDamage > 0.0f && IsReal(*a_hit)) {
				HitLog::Write(std::format(
					"dealt\t{}\t{}\t{}\t{}\t{}\t{:.2f}\t{:.2f}\t{:.2f}\t{:.2f}\t{:.2f}",
					static_cast<const void*>(a_hit),
					SourceOf(*a_hit),
					Describe(a_hit->aggressor.get().get()),
					Describe(a_target),
					Describe(a_hit->weapon.object),
					a_hit->physicalDamage,
					a_hit->healthDamage,
					a_hit->totalDamage,
					a_hit->resistedPhysicalDamage,
					a_hit->resistedTypedDamage));
			}
			OriginalDoHitMe(a_target, a_hit);
		}

		// Address Library id for 1.10.163, and the function's first bytes there.
		struct Function
		{
			const char*                   name;
			std::uint64_t                 id;
			std::array<std::uint8_t, 9>   bytes;

			void* Address() const { return reinterpret_cast<void*>(REL::ID(id).address()); }

			bool AsExpected() const
			{
				if (std::memcmp(Address(), bytes.data(), bytes.size()) == 0) {
					return true;
				}
				REX::ERROR("{} does not start as expected; another plugin may have changed it", name);
				return false;
			}

			template <class T>
			bool Hook(T* a_detour, T** a_original) const
			{
				const auto error = ::Hook::Install(Address(), reinterpret_cast<void*>(a_detour), reinterpret_cast<void**>(a_original));
				if (error) {
					REX::ERROR("could not hook {}: {}", name, error);
				}
				return !error;
			}
		};

		constexpr Function REDUCE_DAMAGE{ "ReduceDamage", 879813, { 0x48, 0x89, 0x4C, 0x24, 0x08, 0x55, 0x53, 0x56, 0x57 } };
		constexpr Function ARMOR_CURVE{ "ArmorCurve", 420470, { 0x48, 0x8B, 0xC4, 0x48, 0x81, 0xEC, 0x88, 0x00, 0x00 } };
		constexpr Function APPLY_TYPES{ "HitData::ApplyDamageTypes", 15680, { 0xF3, 0x0F, 0x11, 0x54, 0x24, 0x18, 0x53, 0x56, 0x57 } };
		// Read from a disassembly: called by ApplyDamageTypes at 0xFC003C.
		constexpr Function APPLY_TYPE{ "the function for one damage type", 308245, { 0x48, 0x89, 0x5C, 0x24, 0x18, 0x48, 0x89, 0x74, 0x24 } };
		constexpr Function CHECK_RESISTANCE{ "Actor::CheckResistance", 1494030, { 0x48, 0x89, 0x5C, 0x24, 0x08, 0x48, 0x89, 0x6C, 0x24 } };
		constexpr Function DO_HIT_ME{ "Actor::DoHitMe", 881215, { 0x48, 0x8B, 0xC4, 0x48, 0x89, 0x50, 0x10, 0x55, 0x56 } };
	}

	namespace
	{
		template <class T, std::size_t N>
		bool Add(T a_function, std::array<T, N>& a_list, std::atomic<std::size_t>& a_count)
		{
			static std::mutex lock;
			std::lock_guard   guard(lock);

			const auto count = a_count.load(std::memory_order_relaxed);
			if (!a_function || count == a_list.size()) {
				return false;
			}
			a_list[count] = a_function;
			a_count.store(count + 1, std::memory_order_release);
			return true;
		}
	}

	bool AddModifier(DamageThreshold::Modifier a_modifier)
	{
		const bool added = Add(a_modifier, modifiers, modifierCount);
		REX::INFO("another plugin {} a damage modifier", added ? "added" : "could not add");
		return added;
	}

	bool AddObserver(DamageThreshold::Observer a_observer)
	{
		const bool added = Add(a_observer, observers, observerCount);
		REX::INFO("another plugin {} a hit observer", added ? "added" : "could not add");
		return added;
	}

	void FindRecords()
	{
		auto* const data = RE::TESDataHandler::GetSingleton();
		if (data && !foundExplosions.load(std::memory_order_relaxed)) {
			for (const auto* explosion : data->GetFormArray<RE::BGSExplosion>()) {
				if (explosion && explosion->formEnchanting) {
					explosionEffects.push_back(explosion->formEnchanting);
				}
			}
			std::ranges::sort(explosionEffects);
			foundExplosions.store(true, std::memory_order_release);
		}
		suitKeywords = data ? data->LookupFormID(SuitParts::FIRST_PROTECTION, SuitParts::PLUGIN) : 0;
		if (suitKeywords != 0) {
			REX::INFO("suits from {} have a rating for each part of the body", SuitParts::PLUGIN);
		}
	}

	std::string LogHeader()
	{
		return "# armor: hit, source, attacker, target, weapon, weapon damage, ammo, ammo damage, pellets, body part, limb, flags, rule on, "
			   "physical before, typed after the game's armor, typed resisted, physical after, health damage after, time in ms\n"
			   "# step: hit, then one kind of its damage: kind, raw, resistance, resistance used, armor on part, natural, "
			   "damage mult, threshold mult, threshold reduction, game share, rule share, hits per second of a spray, pellets that met the armor one by one\n"
			   "# effect: target, item, effect, magnitude, seconds, rule on, then as in step from kind on, body part; raw is the whole effect\n"
			   "# dealt: hit, source, attacker, target, weapon, physical, health damage, total, physical resisted, typed resisted";
	}

	void Install(const Settings& a_settings)
	{
		settings = a_settings;
		if (!REDUCE_DAMAGE.AsExpected() || !ARMOR_CURVE.AsExpected() || !APPLY_TYPES.AsExpected() || !APPLY_TYPE.AsExpected() || !CHECK_RESISTANCE.AsExpected() || !DO_HIT_ME.AsExpected()) {
			REX::ERROR("nothing was changed; the game's own armor formula applies");
			return;
		}

		// The order matters if one fails. The first three do nothing to the game on their own, and typed damage only skips the
		// game's armor once ApplyDamageTypes is hooked, when everything that puts the rule in its place is there.
		if ((!settings.logHits || DO_HIT_ME.Hook(DoHitMeDetour, &OriginalDoHitMe)) &&
			ARMOR_CURVE.Hook(ArmorCurveDetour, &OriginalArmorCurve) &&
			APPLY_TYPE.Hook(ApplyTypeDetour, &OriginalApplyType) &&
			CHECK_RESISTANCE.Hook(CheckResistanceDetour, &OriginalCheckResistance) &&
			REDUCE_DAMAGE.Hook(ReduceDamageDetour, &OriginalReduceDamage) &&
			APPLY_TYPES.Hook(ApplyTypesDetour, &OriginalApplyTypes)) {
			REX::INFO("installed");
		}
	}
}
