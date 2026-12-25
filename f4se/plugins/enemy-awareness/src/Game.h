#pragma once

#include "Awareness.h"

// What the parts of this plugin that talk to the game share.
namespace Game
{
	inline constexpr float UNITS_PER_METER{ 70.0f };

	template <class T>
	T& Field(void* a_object, std::ptrdiff_t a_offset)
	{
		return *reinterpret_cast<T*>(static_cast<std::byte*>(a_object) + a_offset);
	}

	inline Point ToPoint(const RE::NiPoint3& a_point) { return { a_point.x, a_point.y, a_point.z }; }

	inline RE::NiPoint3 ToGame(const Point& a_point) { return { a_point.x, a_point.y, a_point.z }; }

	// Has an enemy say one of the combat AI's lines. False if the game refuses: a friend spoke moments ago, or this voice
	// has no such line. Main thread only.
	inline bool Say(RE::Actor& a_speaker, int a_category, int a_number)
	{
		using Function = bool(void*, RE::Actor*, RE::Actor*, int, int, bool, float);
		static const REL::Relocation<Function*> say{ REL::ID(966312) };
		static const REL::Relocation<void**>    manager{ REL::ID(691257) };
		return *manager && say(*manager, &a_speaker, RE::PlayerCharacter::GetSingleton(), a_category, a_number, true, -1.0f);
	}

	// In a faction together, and not at odds.
	inline bool AreFriends(RE::Actor& a_one, RE::Actor& a_other)
	{
		const auto npc = a_other.GetNPC();
		return npc && !a_one.GetHostileToActor(&a_other) && std::ranges::any_of(npc->factions, [&](const RE::FACTION_RANK& a_entry) {
			return a_entry.faction && a_entry.rank >= 0 && a_one.GetFactionRank(a_entry.faction) >= 0;
		});
	}

	inline Awareness::Key ToKey(const void* a_pointer) { return reinterpret_cast<Awareness::Key>(a_pointer); }
}
