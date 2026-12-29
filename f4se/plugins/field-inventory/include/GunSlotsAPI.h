#pragma once

#include <REX/W32/KERNEL32.h>

#include <cstdint>

// Lets another F4SE plugin see which guns are in the player's slots.
// After load or new game, call synchronously from the player update or a short game/UI task
// with safe access to the player's inventory, never from an independent worker or during load/revert.
// On 1.10.163 player update and short F4SE tasks ran on workers without observed overlap.
// Hold no inventory or plugin locks. The callback runs under the slot and inventory read locks:
// copy what you need before returning, never re-enter, call the game, block or keep pointers.
namespace GunSlots
{
	struct Gun
	{
		std::uint32_t slot;      // 0 and 1 are the primaries, 2 is the sidearm
		std::uint32_t weapon;    // form IDs
		std::uint32_t ammo;      // 0 if it uses none
		std::uint32_t capacity;  // rounds in a magazine, with its attachments
		const char*   name;      // UTF-8 or Latin-1, only valid during the call
	};
	using Add = void (*)(void* a_context, const Gun* a_gun);

	// Calls a_add for each slot that has a gun or another primary weapon in it. False if the slots are off.
	using Function = bool (*)(Add a_add, void* a_context);

	// Null if FieldInventory.dll is missing or older than 0.9.0.
	inline Function Request(const char* a_export = "FieldInventory_GunSlots")
	{
		const auto dll = REX::W32::GetModuleHandleW(L"FieldInventory.dll");
		return dll ? reinterpret_cast<Function>(REX::W32::GetProcAddress(dll, a_export)) : nullptr;
	}

	// Since 0.21.10. Same stack matching, only slot and weapon are populated.
	inline Function RequestIDs()
	{
		return Request("FieldInventory_GunSlotIDs");
	}
}
