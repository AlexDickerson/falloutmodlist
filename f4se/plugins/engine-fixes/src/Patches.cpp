// Fixes that only change a few instructions of the game. Checked against the disassembly of 1.10.163.

#include "Fixes.h"
#include "Patch.h"

namespace
{
	std::uintptr_t At(std::uint64_t a_function, std::ptrdiff_t a_offset = 0)
	{
		return REL::ID(a_function).address() + a_offset;
	}

	std::uintptr_t PlayerPointer()
	{
		return At(412034);
	}
}

// The lockpicking menu turns the pick back to the middle after one breaks. The place is known from Remember Lockpick Angle NG
// (Ungeziefi, GPL-3.0).
bool Fixes::LockpickAngle()
{
	return Patch::Replace(At(1118991, 0x166),
		{ 0x45, 0x89, 0xBE, 0x88, 0x01, 0x00, 0x00 },   // mov [r14+188h], r15d
		{ 0x90, 0x90, 0x90, 0x90, 0x90, 0x90, 0x90 });
}

// Workbenches pick a glow for the item by the menu's style. Now they always take the answer "none".
bool Fixes::CraftingHighlight()
{
	return Patch::Replace(At(638094, 0x133), { 0x74, 0x1A }, { 0xEB, 0x1A });
}

// The item preview of containers and vendors asks for effect 5, a glow. 0 is none.
bool Fixes::PreviewHighlight()
{
	return Patch::Replace(At(1237102, 0x679), { 0xBA, 0x05, 0x00, 0x00, 0x00 }, { 0xBA, 0x00, 0x00, 0x00, 0x00 });
}

// The main menu asks the game whether to show the Creation Club entry. This is the only call.
bool Fixes::CreationClub()
{
	return Patch::Replace(At(270058, 0x530),
		{ 0xE8, 0x1B, 0x02, 0x00, 0x00 },
		{ 0x33, 0xC0, 0x90, 0x90, 0x90 });  // xor eax, eax
}

// Bethesda's server answers with a text for the main menu, which this function passes on.
bool Fixes::MessageOfTheDay()
{
	return Patch::Replace(At(605801), { 0x48, 0x83, 0xEC, 0x68 }, { 0xC3, 0x83, 0xEC, 0x68 });  // ret
}

// The player's lines get the path of a voice file that doesn't exist, as in a mod without voices. The game would then show
// the line as long as reading it takes; the second part ends it at once instead. The idea and the two places come from Silent
// Protagonist NG (TheGamerX20, GPL-3.0), which is for newer versions of the game.
bool Fixes::SilentPlayer()
{
	struct Path
	{
		// Same arguments as the function that finds the file. The game's buffer holds 260 characters.
		static bool Get(void*, char* a_path)
		{
			constexpr std::string_view NO_FILE{ "Data\\Sound\\Voice\\EngineFixes\\Silent.xwm" };
			std::memcpy(a_path, NO_FILE.data(), NO_FILE.size() + 1);
			return true;
		}
	};

	const auto find = At(755245, 0xDB);
	const auto time = At(632367, 0xD13);
	static constexpr Patch::Bytes STORE{ 0xF3, 0x0F, 0x11, 0x86, 0x8C, 0x03, 0x00, 0x00 };  // movss [rsi+38Ch], xmm0
	if (!Patch::Matches(find, { 0xE8 }) || !Patch::Matches(time, STORE)) {
		return false;
	}

	// r15 is the speaker.
	Patch::Code path;
	path << Patch::Bytes{ 0x48, 0xB8 } << PlayerPointer()                                   // mov rax, player
		 << Patch::Bytes{ 0x4C, 0x3B, 0x38 }                                                // cmp r15, [rax]
		 << Patch::Bytes{ 0x48, 0xB8 } << Patch::Target(find)                               // mov rax, the game's function
		 << Patch::Bytes{ 0x75, 0x0A }                                                      // jne over the next one
		 << Patch::Bytes{ 0x48, 0xB8 } << reinterpret_cast<std::uintptr_t>(&Path::Get)      // mov rax, Get
		 << Patch::Bytes{ 0xFF, 0xE0 };                                                     // jmp rax

	// rsi is the speaker, xmm0 the seconds. Nothing after it needs rax or the flags.
	Patch::Code seconds;
	seconds << Patch::Bytes{ 0x48, 0xB8 } << PlayerPointer()                                              // mov rax, player
			<< Patch::Bytes{ 0x48, 0x3B, 0x30 }                                                           // cmp rsi, [rax]
			<< Patch::Bytes{ 0x75, 0x0B }                                                                 // jne to the game's instruction
			<< Patch::Bytes{ 0xC7, 0x86, 0x8C, 0x03, 0x00, 0x00, 0x17, 0xB7, 0xD1, 0x38 }                 // mov [rsi+38Ch], 0.0001
			<< Patch::Bytes{ 0xC3 }                                                                       // ret
			<< STORE << Patch::Bytes{ 0xC3 };                                                             // the game's instruction, ret

	return path.InPlaceOfCall(find) && seconds.CallFrom(time, STORE);
}
