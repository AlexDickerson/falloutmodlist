#pragma once

#include <REX/W32/KERNEL32.h>

// MCM's own layout: shipped defaults, then what the player changed. Works without MCM.
namespace Settings
{
	inline std::int32_t Read(const char* a_section, const char* a_key, std::int32_t a_default)
	{
		const auto shipped = REX::W32::GetPrivateProfileIntA(a_section, a_key, a_default, ".\\Data\\MCM\\Config\\EngineFixes\\settings.ini");
		return static_cast<std::int32_t>(REX::W32::GetPrivateProfileIntA(a_section, a_key, static_cast<std::int32_t>(shipped), ".\\Data\\MCM\\Settings\\EngineFixes.ini"));
	}
}
