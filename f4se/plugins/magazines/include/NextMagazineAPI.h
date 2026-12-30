#pragma once

#include <REX/W32/KERNEL32.h>

#include <cstdint>

// Lets another F4SE plugin show and change which ammo goes into the gun in the player's hands next. Needs AmmoSwitch.dll too:
// without it a gun only has its own ammo. Call from the player update or a short F4SE task, and hold no locks.
namespace NextMagazine
{
	struct Ammo
	{
		std::uint32_t ammo;       // form ID
		std::int32_t  magazines;  // spare ones with this ammo in them. -1 if the gun has none and loads loose rounds
		std::uint32_t rounds;     // in those magazines, or carried outside the gun if it has none
		bool          loaded;     // in the gun now
		bool          next;       // goes in at the next reload
	};
	using Add = void (*)(void* a_context, const Ammo* a_ammo);

	// Calls a_add for each type the player can choose now, in a fixed order. False without a gun that uses ammo.
	using List = bool (*)(Add a_add, void* a_context);

	// Chooses one of them by its form ID, or the one after the current choice with 0, and says so on the HUD. The reload key
	// then loads it. Choosing what is loaded takes the choice back. False if there is no other type, or it isn't on the list.
	using Choose = bool (*)(std::uint32_t a_ammo);

	template <class F>
	F Request(const char* a_name)
	{
		const auto dll = REX::W32::GetModuleHandleW(L"Magazines.dll");
		return dll ? reinterpret_cast<F>(REX::W32::GetProcAddress(dll, a_name)) : nullptr;
	}

	// Null if Magazines.dll is missing or older than 0.7.0.
	inline List   RequestList() { return Request<List>("Magazines_NextAmmoList"); }
	inline Choose RequestChoose() { return Request<Choose>("Magazines_ChooseNextAmmo"); }
}
