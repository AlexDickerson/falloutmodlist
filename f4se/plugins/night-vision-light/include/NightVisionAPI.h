#pragma once

#include <REX/W32/KERNEL32.h>

#include <cstdint>

namespace NightVisionAPI
{
	struct State
	{
		bool enabled{};
		std::int32_t key{};  // Windows virtual key, zero means unbound
	};

	// Call from a short F4SE task. False if unavailable or no worn source.
	using Read = bool (*)(State*);

	inline Read Request()
	{
		const auto dll = REX::W32::GetModuleHandleW(L"NightVisionLight.dll");
		return dll ? reinterpret_cast<Read>(REX::W32::GetProcAddress(dll, "NightVisionLight_Read")) : nullptr;
	}
}
