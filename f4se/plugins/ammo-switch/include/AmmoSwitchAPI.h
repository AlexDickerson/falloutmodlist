#pragma once

#include <REX/W32/KERNEL32.h>

#include <cstdint>

// Lets our other plugins ask AmmoSwitch.dll. Request the functions once the game's data is loaded; they are null without the
// DLL or with one older than 0.2.0.
namespace AmmoSwitchAPI
{
	using Add = void (*)(void* a_context, std::uint32_t a_ammo);

	// Calls a_add for each ammo type that a gun chambered for a_ammo can load, in list order and with a_ammo itself. Nothing if
	// it has no alternatives. Any thread, and it never calls the game.
	using Types = void (*)(std::uint32_t a_ammo, Add a_add, void* a_context);

	// Changes the ammo of the gun in the player's hands and starts the reload. False, with nothing changed, if the game refuses
	// a reload now, the gun can't load that ammo or none is carried. From the player update or a short F4SE task, without locks.
	using Load = bool (*)(std::uint32_t a_ammo);

	template <class F>
	F Request(const char* a_name)
	{
		const auto dll = REX::W32::GetModuleHandleW(L"AmmoSwitch.dll");
		return dll ? reinterpret_cast<F>(REX::W32::GetProcAddress(dll, a_name)) : nullptr;
	}

	inline Types RequestTypes() { return Request<Types>("AmmoSwitch_Types"); }
	inline Load  RequestLoad() { return Request<Load>("AmmoSwitch_Load"); }
}
