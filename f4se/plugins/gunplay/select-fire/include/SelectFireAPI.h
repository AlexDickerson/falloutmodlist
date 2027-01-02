#pragma once

#include <FeatureLink.h>

#include <cstdint>

// Lets another F4SE plugin show and switch the fire mode of a gun the player carries, in hand or not.
// Call it from a short F4SE task, once the game's data is loaded. a_weapon is the gun's TESObjectWEAP, a_data its
// instance data. The mode is remembered for each type of gun, so two copies share it.
namespace SelectFireAPI
{
	struct Mode
	{
		std::int32_t mode{ 0 };         // 0 single shots only, 1 semi-auto, 2 burst, 3 full auto, 4 fast full auto
		std::int32_t rounds{ 0 };       // in a burst
		bool         switches{ false };  // the gun has more than one mode
		std::int32_t key{ 0 };          // the switch's own key, a Windows virtual key code
	};

	using Read = bool (*)(const void* a_weapon, const void* a_data, Mode* a_mode);
	using Next = bool (*)(const void* a_weapon, const void* a_data);  // false if there is nothing to switch, or not now

	template <class F>
	F Request(const char* a_name)
	{
		const auto dll = FeatureLink::Find(L"IronManGunplay.dll", "SelectFire");
		return dll ? reinterpret_cast<F>(REX::W32::GetProcAddress(dll, a_name)) : nullptr;
	}

	// Null if SelectFire is missing or older than 0.11.0.
	inline Read RequestRead() { return Request<Read>("SelectFire_Read"); }
	inline Next RequestNext() { return Request<Next>("SelectFire_Next"); }
}
