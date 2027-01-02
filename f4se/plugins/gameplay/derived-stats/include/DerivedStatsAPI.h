#pragma once

#include <FeatureLink.h>

namespace RE
{
	class TBO_InstanceData;
	class TESForm;
}

// Lets another F4SE plugin ask how much Endurance a piece of armor needs. Call it once the game's data is loaded.
namespace DerivedStats
{
	// 0 for anything that needs none, such as clothes, helmets and power armor. a_instance is the armor with its attachments,
	// or null for the plain one. What counts is the average over torso, arms and legs. For a piece that covers only some of
	// them, a_fullSet becomes true, and the answer is what a full set of such pieces needs.
	using Function = float (*)(const RE::TESForm* a_armor, const RE::TBO_InstanceData* a_instance, bool* a_fullSet);

	// Null if DerivedStats is missing or older than 0.3.0.
	inline Function Request()
	{
		const auto dll = FeatureLink::Find(L"IronManGameplay.dll", "DerivedStats");
		return dll ? reinterpret_cast<Function>(REX::W32::GetProcAddress(dll, "DerivedStats_ArmorNeeded")) : nullptr;
	}
}
