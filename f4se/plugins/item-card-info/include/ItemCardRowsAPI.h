#pragma once

#include <REX/W32/KERNEL32.h>

namespace RE
{
	class TBO_InstanceData;
	class TESForm;
}

// Lets another F4SE plugin show the rows that Item Card Info adds to the game's item cards.
// Call it on the main thread, once the game's data is loaded.
namespace ItemCardRows
{
	// Gets one row, as UTF-8. The texts are only valid during the call.
	using Add = void (*)(void* a_context, const char* a_label, const char* a_value);

	// Calls a_add once for each row, in the card's order. a_instance is the item with its attachments, or null.
	// The mod author is left out, because its text is shortened for the card. Use ModCredits.h for it.
	using Function = void (*)(const RE::TESForm* a_item, const RE::TBO_InstanceData* a_instance, Add a_add, void* a_context);

	// Null if ItemCardInfo.dll is missing or older than 0.6.0.
	inline Function Request()
	{
		const auto dll = REX::W32::GetModuleHandleW(L"ItemCardInfo.dll");
		return dll ? reinterpret_cast<Function>(REX::W32::GetProcAddress(dll, "ItemCardInfo_Rows")) : nullptr;
	}
}
