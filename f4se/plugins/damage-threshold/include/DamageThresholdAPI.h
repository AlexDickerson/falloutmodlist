#pragma once

#include <REX/W32/KERNEL32.h>

#include <cstdint>

namespace RE
{
	class Actor;
	class HitData;
	class TESAmmo;
}

// Lets another F4SE plugin change how a hit meets armor. Include this file and, at F4SE's kPostLoad message:
//
//   if (const auto* api = DamageThreshold::Request()) { api->AddModifier(MyModifier); }
//
// To see how a hit turned out, use AddObserver instead.
//
// The result is: damage * damageMult - max(0, threshold * thresholdMult - thresholdReduction), and at least the
// minimum share of damage * damageMult. Each pellet of a shot goes through this with its part of the damage and the
// whole threshold, so a reduction counts for every pellet.
namespace DamageThreshold
{
	inline constexpr std::uint32_t API_VERSION = 2;

	enum class Kind : std::uint32_t
	{
		Physical,
		Energy,
		Fire,
		Cold,
		Electric
	};

	enum class Part : std::uint32_t
	{
		Torso,
		Head,
		LeftArm,
		RightArm,
		LeftLeg,
		RightLeg,
		WholeBody  // explosions; the threshold is the average over the other six
	};

	// Any hit that meets armor: gunshots, melee, creature attacks and explosions. Effects such as burning don't come here.
	struct Shot
	{
		const RE::HitData* hit;
		const RE::TESAmmo* ammo;  // the round that was fired, even if the gun has switched since; null for melee and explosions
		const RE::Actor*   target;
		Kind               kind;
		Part               part;
		float              damage;     // the whole hit, before armor and before a shot splits into pellets
		float              threshold;  // armor on the part plus the target's natural resistance. Every pellet meets it, and a spray once a second
	};

	// Starts neutral. Each modifier sees what the ones before it set. Negative or non-finite values count as neutral.
	struct Modifiers
	{
		float damageMult{ 1.0f };
		float thresholdMult{ 1.0f };
		float thresholdReduction{ 0.0f };
	};

	// Called once per kind of damage in a hit, on the game's worker threads and also for damage estimates. It must be
	// thread-safe and must not throw. While the rule is off, the result only shows in the hit log.
	using Modifier = void (*)(const Shot& a_shot, Modifiers& a_modifiers);

	// How one kind of damage in a hit turned out.
	struct Outcome
	{
		Kind  kind;
		float damage;       // before armor, for the whole shot, with the modifiers' damageMult
		float threshold;    // before the modifiers. For all pellets together, or one hit's part of it for a spray
		float metThreshold; // after the modifiers, such as armor piercing. 0 if they removed all of it
		float dealt;        // what got through
	};

	struct Result
	{
		const RE::HitData* hit;
		const RE::Actor*   target;
		Part               part;
		const Outcome*     outcomes;  // one for each kind of damage that met armor, at least one
		std::uint32_t      count;
		float              minimumShare;  // the share of a hit that always gets through, from the settings
	};

	// Called once per hit, after armor and only while the rule is on. Damage estimates are left out, and so are effects
	// such as burning. The same threads and rules as for a Modifier apply. The pointers are only valid during the call.
	using Observer = void (*)(const Result& a_result);

	struct Interface
	{
		std::uint32_t version;
		bool (*AddModifier)(Modifier a_modifier);  // false if it could not be added
		bool (*AddObserver)(Observer a_observer);  // since version 2; false if it could not be added
	};

	// Null if DamageThreshold.dll is missing or older than this file. A newer DLL still accepts older files.
	inline const Interface* Request()
	{
		const auto dll = REX::W32::GetModuleHandleW(L"DamageThreshold.dll");
		if (!dll) {
			return nullptr;
		}
		using Function = const Interface* (*)(std::uint32_t);
		const auto request = reinterpret_cast<Function>(REX::W32::GetProcAddress(dll, "DamageThreshold_Request"));
		return request ? request(API_VERSION) : nullptr;
	}
}
