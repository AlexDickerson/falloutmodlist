#pragma once

#include <FeatureLink.h>

#include <cstdint>

// Lets another F4SE plugin ask whether a gun has no magazines, such as a tube shotgun. Any thread, once the game's data is loaded.
namespace LooseGuns
{
	using Function = bool (*)(std::uint32_t a_weapon);

	// Null if Magazines is missing or older than 0.4.0.
	inline Function Request()
	{
		const auto dll = FeatureLink::Find(L"IronManGunplay.dll", "Magazines");
		return dll ? reinterpret_cast<Function>(REX::W32::GetProcAddress(dll, "Magazines_IsLoose")) : nullptr;
	}

	// The rounds left in a gun that was put away during this fight, -1 if it will be full when it is drawn. Any thread.
	using Loaded = std::int32_t (*)(std::uint32_t a_weapon, std::uint32_t a_ammo);

	// Null if Magazines is missing or older than 0.7.0.
	inline Loaded RequestLoaded()
	{
		const auto dll = FeatureLink::Find(L"IronManGunplay.dll", "Magazines");
		return dll ? reinterpret_cast<Loaded>(REX::W32::GetProcAddress(dll, "Magazines_Loaded")) : nullptr;
	}
}
