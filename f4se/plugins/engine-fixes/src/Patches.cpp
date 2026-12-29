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

// For a lighting material with wet screen space reflections on, the game sets a flag at +D5h. Only environment map materials
// are that large, so for any other it writes past the material's end, into whatever lies next to it. This asks the material
// for its type first, as ApplyMaterialData does (ID 108626 +E3). The write itself has to stay: ID 631265 relies on it.
bool Fixes::WetMaterialCrash()
{
	// rbx and rdi are the game's, and both survive. The type is asked for through the material's table, so the other registers
	// that a call may change are saved around it.
	Patch::Code check;
	check << Patch::Bytes{ 0x80, 0x7B, 0x54, 0x01 }                            // cmp byte [rbx+54h], 1
		  << Patch::Bytes{ 0x75, 0x5C }                                        // jne to ret
		  << Patch::Bytes{ 0x52, 0x41, 0x50, 0x41, 0x51, 0x41, 0x52, 0x41, 0x53 }  // push rdx, r8, r9, r10, r11
		  << Patch::Bytes{ 0x48, 0x83, 0xEC, 0x60 }                            // sub rsp, 60h
		  << Patch::Bytes{ 0x0F, 0x29, 0x54, 0x24, 0x20 }                      // movaps [rsp+20h], xmm2
		  << Patch::Bytes{ 0x0F, 0x29, 0x5C, 0x24, 0x30 }                      // movaps [rsp+30h], xmm3
		  << Patch::Bytes{ 0x0F, 0x29, 0x64, 0x24, 0x40 }                      // movaps [rsp+40h], xmm4
		  << Patch::Bytes{ 0x0F, 0x29, 0x6C, 0x24, 0x50 }                      // movaps [rsp+50h], xmm5
		  << Patch::Bytes{ 0x48, 0x8B, 0x4F, 0x58 }                            // mov rcx, [rdi+58h]
		  << Patch::Bytes{ 0x48, 0x8B, 0x01 }                                  // mov rax, [rcx]
		  << Patch::Bytes{ 0xFF, 0x50, 0x28 }                                  // call [rax+28h], GetType
		  << Patch::Bytes{ 0x83, 0xF8, 0x01 }                                  // cmp eax, 1, an environment map
		  << Patch::Bytes{ 0x75, 0x0B }                                        // jne over the write
		  << Patch::Bytes{ 0x48, 0x8B, 0x47, 0x58 }                            // mov rax, [rdi+58h]
		  << Patch::Bytes{ 0xC6, 0x80, 0xD5, 0x00, 0x00, 0x00, 0x01 }          // mov byte [rax+D5h], 1
		  << Patch::Bytes{ 0x0F, 0x28, 0x54, 0x24, 0x20 }                      // movaps xmm2, [rsp+20h]
		  << Patch::Bytes{ 0x0F, 0x28, 0x5C, 0x24, 0x30 }                      // movaps xmm3, [rsp+30h]
		  << Patch::Bytes{ 0x0F, 0x28, 0x64, 0x24, 0x40 }                      // movaps xmm4, [rsp+40h]
		  << Patch::Bytes{ 0x0F, 0x28, 0x6C, 0x24, 0x50 }                      // movaps xmm5, [rsp+50h]
		  << Patch::Bytes{ 0x48, 0x83, 0xC4, 0x60 }                            // add rsp, 60h
		  << Patch::Bytes{ 0x41, 0x5B, 0x41, 0x5A, 0x41, 0x59, 0x41, 0x58, 0x5A }  // pop r11, r10, r9, r8, rdx
		  << Patch::Bytes{ 0xC3 };                                             // ret

	return check.CallFrom(At(559354, 0x435),
		{ 0x80, 0x7B, 0x54, 0x01,                                              // cmp byte [rbx+54h], 1
			0x75, 0x0B,                                                        // jne past the write
			0x48, 0x8B, 0x47, 0x58,                                            // mov rax, [rdi+58h]
			0xC6, 0x80, 0xD5, 0x00, 0x00, 0x00, 0x01 });                       // mov byte [rax+D5h], 1
}
