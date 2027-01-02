#pragma once

#include <FeatureLink.h>

namespace RE
{
	class TBO_InstanceData;
	class TESForm;
}

// Lets another F4SE plugin ask how loud a gun is to enemies. Call it once the game's data is loaded.
namespace GunNoise
{
	// The noise of the player's shot with this gun's own round, the number the README's table explains. Below 0 for
	// anything that isn't a gun. a_instance is the gun with its attachments, or null for the plain gun.
	using Function = int (*)(const RE::TESForm* a_gun, const RE::TBO_InstanceData* a_instance);

	// Null if GunNoise is missing or older than 0.2.0.
	inline Function Request()
	{
		const auto dll = FeatureLink::Find(L"IronManGunplay.dll", "GunNoise");
		return dll ? reinterpret_cast<Function>(REX::W32::GetProcAddress(dll, "GunNoise_Shot")) : nullptr;
	}
}
