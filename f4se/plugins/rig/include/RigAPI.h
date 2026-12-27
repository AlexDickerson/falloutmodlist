#pragma once

#include <REX/W32/KERNEL32.h>

#include <cstdint>

// Lets our other plugins ask Rig.dll. Request the functions once the game's data is loaded; they are null without the DLL.
namespace RigAPI
{
	// How many spare magazines this gun gets, at least one. -1 if the rig has no say, so use your own number.
	// Any thread. It never calls the game.
	using Magazines = std::int32_t (*)(std::uint32_t a_weapon, std::uint32_t a_capacity);

	// Opens the rig screen once the game runs again. Close your own panel first. Main thread.
	using Open = void (*)();

	template <class F>
	F Request(const char* a_name)
	{
		const auto dll = REX::W32::GetModuleHandleW(L"Rig.dll");
		return dll ? reinterpret_cast<F>(REX::W32::GetProcAddress(dll, a_name)) : nullptr;
	}

	inline Magazines RequestMagazines() { return Request<Magazines>("Rig_Magazines"); }
	inline Open      RequestOpen() { return Request<Open>("Rig_Open"); }
}
