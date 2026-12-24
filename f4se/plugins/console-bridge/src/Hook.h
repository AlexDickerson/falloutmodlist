#pragma once

// Kept apart from the game headers because MinHook brings in Windows.h.
namespace Hook
{
	// Redirects a_target to a_detour. a_original receives a pointer that calls the old code.
	// Returns nullptr on success, otherwise the reason.
	const char* Install(void* a_target, void* a_detour, void** a_original);
}
