// Adapted from GELUXRUM/Outfit-ReDress-Fix 1.0.0, src/hooks.cpp.
// Copyright (c) 2023 GELUXRUM. MIT, see data/EngineFixes/Outfit-ReDress-Fix-LICENSE.txt.
#include "Fixes.h"
#include "Outfit.h"
#include "Patch.h"

#include <REX/W32/KERNEL32.h>

namespace
{
	using Update = void(RE::AIProcess*, RE::RESET_3D_FLAGS);  // AIProcess::Set3DUpdateFlag in CommonLibF4
	Update* original;

	void UpdateModel(RE::AIProcess* a_process, RE::RESET_3D_FLAGS)
	{
		original(a_process, RE::RESET_3D_FLAGS::kModel);
	}
}

bool Fixes::OutfitRedress()
{
	// kPostLoad sees the old plugin in either load order, even under a renamed DLL.
	const bool loaded = REX::W32::GetModuleHandleA("Outfit-ReDress-Fix.dll") != nullptr;
	const bool registered = F4SE::GetPluginInfo("Outfit-ReDress-Fix") != nullptr;
	// 1.10.163 ends this path in RedressIfNeeded with a five-byte tail jump.
	const auto jump = REL::ID(323782).address() + 0x29;  // RVA 0xDB7DB9
	const auto target = REL::ID(236542).address();       // RVA 0xE74920
	const auto opcode = *reinterpret_cast<const std::uint8_t*>(jump);
	switch (Outfit::Decide(loaded, registered, opcode, Patch::Target(jump) == target)) {
	case Outfit::Action::standDown:
		REX::INFO("off: bOutfitRedress because Outfit-ReDress-Fix.dll is loaded");
		return false;
	case Outfit::Action::install:
		original = reinterpret_cast<Update*>(target);
		REL::GetTrampoline().write_jmp<5>(jump, UpdateModel);
		return Patch::Matches(jump, { 0xE9 }) && Patch::Target(jump) != target;
	default:
		return false;
	}
}
