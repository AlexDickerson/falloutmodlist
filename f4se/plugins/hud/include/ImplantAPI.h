#pragma once

#include <REX/W32/KERNEL32.h>

// Lets our inventory panel ask FieldHUD.dll about the implant's modules. Request the functions once the game's data is
// loaded; they are null without the DLL.
namespace ImplantAPI
{
	// As JSON: {"on":true,"slots":2,"swap":true,"modules":[{"id":1,"name":"Navigation","what":"Compass and quest markers",
	// "fitted":false}]}, with only the modules the player has found. "on" is false while the
	// HUD needs no modules, and "swap" says whether they can be swapped here and now.
	// The text is only valid during a_receive, which runs before this returns. Main thread.
	using State = void (*)(void (*a_receive)(void* a_context, const char* a_json), void* a_context);

	// Takes out one module and fits another, by their ids: "swap <out> <in>", with 0 for none. A change that isn't
	// possible is left out silently, so ask for the state afterwards. False if there is no such command. Main thread.
	using Command = bool (*)(const char* a_name, const char* a_text);

	template <class F>
	F Request(const char* a_name)
	{
		const auto dll = REX::W32::GetModuleHandleW(L"FieldHUD.dll");
		return dll ? reinterpret_cast<F>(REX::W32::GetProcAddress(dll, a_name)) : nullptr;
	}

	inline State   RequestState() { return Request<State>("Implant_State"); }
	inline Command RequestCommand() { return Request<Command>("Implant_Command"); }
}
