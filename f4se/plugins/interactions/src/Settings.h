#pragma once

#include <REX/W32/KERNEL32.h>

// MCM's own layout: shipped defaults, then what the player changed. Works without MCM.
namespace Settings
{
	inline bool Read(const char* a_section, const char* a_key)
	{
		const auto shipped = REX::W32::GetPrivateProfileIntA(a_section, a_key, 1, ".\\Data\\MCM\\Config\\Interactions\\settings.ini");
		return REX::W32::GetPrivateProfileIntA(a_section, a_key, static_cast<std::int32_t>(shipped), ".\\Data\\MCM\\Settings\\Interactions.ini") != 0;
	}
}
