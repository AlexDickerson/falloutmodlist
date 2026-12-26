// Fixes to how people treat the player.

#include "Fixes.h"
#include "Patch.h"
#include "Settings.h"

namespace
{
	bool IsCreature(const RE::Actor& a_actor)
	{
		static const auto animal = RE::TESForm::GetFormByID<RE::BGSKeyword>(0x013798);    // ActorTypeAnimal
		static const auto creature = RE::TESForm::GetFormByID<RE::BGSKeyword>(0x013795);  // ActorTypeCreature
		return (animal && a_actor.HasKeyword(animal)) || (creature && a_actor.HasKeyword(creature));
	}

	// The game asks how somebody the player has hit feels about them. A friend forgives a few hits during a fight, by the game
	// settings iFriendHitCombatAllowed and iFriendHitNonCombatAllowed, and somebody neutral none at all.
	struct Reaction
	{
		static RE::FIGHT_REACTION Hook(RE::Actor* a_victim, RE::Actor* a_player)
		{
			const auto reaction = original(a_victim, a_player);
			if (reaction != RE::FIGHT_REACTION::kNeutral || !a_victim || a_victim->GetHostileToActor(a_player) || IsCreature(*a_victim)) {
				return reaction;
			}
			return RE::FIGHT_REACTION::kFriend;
		}

		static inline RE::FIGHT_REACTION (*original)(RE::Actor*, RE::Actor*){ nullptr };
	};

	// While a character moves, the game looks at each other character it touches. Bit 27 of the other one's flags means to walk
	// through it. Runs on Havok's threads.
	struct Touch
	{
		static std::uint32_t Flags(const std::byte* a_other, const std::byte* a_moving)
		{
			constexpr std::uint32_t NO_COLLISION{ 1u << 27 };

			const auto flags = *reinterpret_cast<const std::uint32_t*>(a_other + 0x300);
			const auto player = RE::PlayerCharacter::GetSingleton();
			return player && Owner(a_moving) == player && IsCompanion(Owner(a_other)) ? flags | NO_COLLISION : flags;
		}

	private:
		static const RE::TESObjectREFR* Owner(const std::byte* a_controller)
		{
			return *reinterpret_cast<const RE::TESObjectREFR* const*>(a_controller + 0x3E0);
		}

		static bool IsCompanion(const RE::TESObjectREFR* a_ref)
		{
			// The flag Papyrus IsPlayerTeammate reads.
			const auto actor = a_ref ? a_ref->As<RE::Actor>() : nullptr;
			return actor && (actor->niFlags.flags & (1u << 26)) != 0;
		}
	};

	// Before somebody greets the player, the game asks how far away they are.
	struct Greeting
	{
		static float Hook(RE::TESObjectREFR* a_player, RE::TESObjectREFR* a_person, std::uint32_t a_3, std::uint32_t a_4, std::uint8_t a_5)
		{
			const auto distance = original(a_player, a_person, a_3, a_4, a_5);
			return a_player && a_person && !Faces(*a_player, *a_person) ? std::numeric_limits<float>::max() : distance;
		}

		static bool Faces(const RE::TESObjectREFR& a_player, const RE::TESObjectREFR& a_person)
		{
			constexpr float TURN{ 6.2831853f };

			const auto  from = a_player.GetPosition();
			const auto  to = a_person.GetPosition();
			const float heading = std::atan2(to.x - from.x, to.y - from.y);
			return std::abs(std::remainder(heading - a_player.data.angle.z, TURN)) < angle;
		}

		static inline float angle{ 0.0f };
		static inline float (*original)(RE::TESObjectREFR*, RE::TESObjectREFR*, std::uint32_t, std::uint32_t, std::uint8_t){ nullptr };
	};
}

bool Fixes::StrayHits()
{
	return Patch::Call(REL::ID(577395).address() + 0x1E0, &Reaction::Hook, Reaction::original);
}

bool Fixes::CompanionCollision()
{
	// rax is the other character and is needed later, r12 the moving one. The flags go to ecx.
	Patch::Code code;
	code << Patch::Bytes{ 0x50 }                                                             // push rax
		 << Patch::Bytes{ 0x48, 0x83, 0xEC, 0x20 }                                           // sub rsp, 20h
		 << Patch::Bytes{ 0x48, 0x8B, 0xC8 }                                                 // mov rcx, rax
		 << Patch::Bytes{ 0x49, 0x8B, 0xD4 }                                                 // mov rdx, r12
		 << Patch::Bytes{ 0x48, 0xB8 } << reinterpret_cast<std::uintptr_t>(&Touch::Flags)    // mov rax, Flags
		 << Patch::Bytes{ 0xFF, 0xD0 }                                                       // call rax
		 << Patch::Bytes{ 0x48, 0x83, 0xC4, 0x20 }                                           // add rsp, 20h
		 << Patch::Bytes{ 0x8B, 0xC8 }                                                       // mov ecx, eax
		 << Patch::Bytes{ 0x58, 0xC3 };                                                      // pop rax, ret
	return code.CallFrom(REL::ID(1192093).address() + 0x5EA, { 0x8B, 0x88, 0x00, 0x03, 0x00, 0x00 });  // mov ecx, [rax+300h]
}

bool Fixes::Greetings()
{
	Greeting::angle = static_cast<float>(std::clamp(Settings::Read("Greetings", "iAngle", 30), 0, 180)) * 0.0174533f;
	return Patch::Call(REL::ID(415818).address() + 0x3D2, &Greeting::Hook, Greeting::original);
}

// The game setting fAIMinGreetingDistance, which only the greeting reads.
bool Fixes::GreetingDistance()
{
	const auto distance = reinterpret_cast<float*>(REL::ID(855965).address());
	const auto wanted = static_cast<float>(std::clamp(Settings::Read("Greetings", "iDistance", 175), 0, 1000));
	if (!(*distance > 0.0f && *distance < 10000.0f)) {
		return false;
	}
	REX::INFO("greeting distance: {:g} instead of {:g}", wanted, *distance);
	*distance = wanted;
	return true;
}
