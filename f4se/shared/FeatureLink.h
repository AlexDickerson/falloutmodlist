#pragma once

#include <REX/W32/KERNEL32.h>

// How one feature finds another, in the same DLL or not.
namespace FeatureLink
{
	// The DLL that holds a feature, or null if it is missing or the feature is off. Ask once the game's data is loaded.
	inline REX::W32::HMODULE Find(const wchar_t* a_dll, const char* a_feature)
	{
		const auto dll = REX::W32::GetModuleHandleW(a_dll);
		const auto isOn = dll ? reinterpret_cast<bool (*)(const char*)>(REX::W32::GetProcAddress(dll, "IronMan_IsOn")) : nullptr;
		return isOn && isOn(a_feature) ? dll : nullptr;
	}
}
