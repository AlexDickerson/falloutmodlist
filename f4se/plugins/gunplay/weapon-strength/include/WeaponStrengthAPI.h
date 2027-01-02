#pragma once

#include <FeatureLink.h>

namespace RE
{
	class TBO_InstanceData;
	class TESForm;
}

// Lets another F4SE plugin ask how much Strength a gun needs. Call it on the main thread, once the game's data is loaded.
namespace WeaponStrength
{
	// The Strength the player needs for this gun, after their perks. 0 for anything that needs none.
	// a_instance is the gun with its attachments, or null for the plain gun.
	using Function = float (*)(const RE::TESForm* a_gun, const RE::TBO_InstanceData* a_instance);

	// Null if WeaponStrength is missing.
	inline Function Request()
	{
		const auto dll = FeatureLink::Find(L"IronManGunplay.dll", "WeaponStrength");
		return dll ? reinterpret_cast<Function>(REX::W32::GetProcAddress(dll, "WeaponStrength_Needed")) : nullptr;
	}
}
