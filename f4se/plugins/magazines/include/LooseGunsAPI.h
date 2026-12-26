#pragma once

#include <REX/W32/KERNEL32.h>

#include <cstdint>

// Lets another F4SE plugin ask whether a gun has no magazines, such as a tube shotgun. Any thread, once the game's data is loaded.
namespace LooseGuns
{
	using Function = bool (*)(std::uint32_t a_weapon);

	// Null if Magazines.dll is missing or older than 0.4.0.
	inline Function Request()
	{
		const auto dll = REX::W32::GetModuleHandleW(L"Magazines.dll");
		return dll ? reinterpret_cast<Function>(REX::W32::GetProcAddress(dll, "Magazines_IsLoose")) : nullptr;
	}
}
