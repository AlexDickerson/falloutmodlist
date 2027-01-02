#pragma once

#include <FeatureLink.h>

#include <cstdint>

// Lets our other plugins ask Rig. Request the functions once the game's data is loaded; they are null without the DLL.
namespace RigAPI
{
	// How many spare magazines this gun gets, at least one. -1 if the rig has no say, so use your own number.
	// Any thread. It never calls the game.
	using Magazines = std::int32_t (*)(std::uint32_t a_weapon, std::uint32_t a_capacity);

	// The same, with the ammo chosen for each of them: writes at most a_room form IDs. 0 is no choice, so the gun's standard
	// ammo, and NOT_READY a magazine that is still being filled after a change of ammo. Rig 0.5.0 or newer.
	using Loads = std::int32_t (*)(std::uint32_t a_weapon, std::uint32_t a_capacity, std::uint32_t* a_ammo, std::uint32_t a_room);
	inline constexpr std::uint32_t NOT_READY{ 0xFFFFFFFF };

	// Opens the rig screen once the game runs again. Close your own panel first. Main thread.
	using Open = void (*)();

	// The rig screen's data as JSON, as showRig in views/Rig/rig.js reads it. The text is only valid during a_receive, which
	// runs before this returns. False, without a call, if there is nothing to show. Main thread.
	using State = bool (*)(void (*a_receive)(void* a_context, const char* a_json), void* a_context);

	// One change, by the name and text that rig.js sends to the game: "gamePouch", "gameAid", "gameAdd", "gameRemove" or
	// "gameWear". False if there is no such command. A change that isn't possible, such as in a fight, is left out silently, so
	// ask for the state afterwards. After "gameWear" ask once more 0.4 seconds later, when the game has put it on. Main thread.
	using Command = bool (*)(const char* a_name, const char* a_text);

	// The item in one of the consumable pouches, counted from 0, by its form ID. 0 for an empty one or none. Any thread.
	using AidItem = std::uint32_t (*)(std::uint32_t a_pouch);

	template <class F>
	F Request(const char* a_name)
	{
		const auto dll = FeatureLink::Find(L"IronManGunplay.dll", "Rig");
		return dll ? reinterpret_cast<F>(REX::W32::GetProcAddress(dll, a_name)) : nullptr;
	}

	inline Magazines RequestMagazines() { return Request<Magazines>("Rig_Magazines"); }
	inline Loads     RequestLoads() { return Request<Loads>("Rig_Loads"); }
	inline State     RequestState() { return Request<State>("Rig_State"); }
	inline Command   RequestCommand() { return Request<Command>("Rig_Command"); }
	inline AidItem   RequestAidItem() { return Request<AidItem>("Rig_AidItem"); }
	inline Open      RequestOpen() { return Request<Open>("Rig_Open"); }
}
