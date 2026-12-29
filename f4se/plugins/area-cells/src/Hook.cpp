#include "Hook.h"

#include <MinHook.h>

namespace Hook
{
	const char* Install(void* a_target, void* a_detour, void** a_original)
	{
		auto status = MH_Initialize();
		if (status == MH_OK || status == MH_ERROR_ALREADY_INITIALIZED) {
			status = MH_CreateHook(a_target, a_detour, a_original);
		}
		if (status == MH_OK) {
			status = MH_EnableHook(a_target);
		}
		return status == MH_OK ? nullptr : MH_StatusToString(status);
	}

	std::size_t Readable(const void* a_data, std::size_t a_size)
	{
		constexpr DWORD READ{ PAGE_READONLY | PAGE_READWRITE | PAGE_WRITECOPY | PAGE_EXECUTE_READ | PAGE_EXECUTE_READWRITE | PAGE_EXECUTE_WRITECOPY };

		const auto start = reinterpret_cast<std::size_t>(a_data);
		auto       at = start;
		while (at < start + a_size) {
			MEMORY_BASIC_INFORMATION about{};
			if (!VirtualQuery(reinterpret_cast<const void*>(at), &about, sizeof(about)) || about.State != MEM_COMMIT || !(about.Protect & READ) || (about.Protect & PAGE_GUARD)) {
				break;
			}
			at = reinterpret_cast<std::size_t>(about.BaseAddress) + about.RegionSize;
		}
		return at >= start + a_size ? a_size : at - start;
	}
}
