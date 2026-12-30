#pragma once

#include <REX/W32/KERNEL32.h>

#include <cstdint>

// Lets another F4SE plugin show the switches for the flashlight and laser of the gun in hand.
// Call it from a short F4SE task, once the game's data is loaded.
namespace GunLightsAPI
{
	struct State
	{
		bool         hasLight{ false };  // the gun in hand has one and is drawn
		bool         light{ false };
		bool         hasLaser{ false };
		bool         laser{ false };
		std::int32_t lightKey{ 0 };  // Windows virtual key codes, 0 for none
		std::int32_t laserKey{ 0 };
	};

	using Read = bool (*)(State* a_state);

	// Null if GunLights.dll is missing or older than 0.2.0.
	inline Read Request()
	{
		const auto dll = REX::W32::GetModuleHandleW(L"GunLights.dll");
		return dll ? reinterpret_cast<Read>(REX::W32::GetProcAddress(dll, "GunLights_Read")) : nullptr;
	}
}
