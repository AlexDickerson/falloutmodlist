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
}
