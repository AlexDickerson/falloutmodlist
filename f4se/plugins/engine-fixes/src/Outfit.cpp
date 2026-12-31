// Adapted from GELUXRUM/Outfit-ReDress-Fix 1.0.0, src/hooks.cpp.
// Copyright (c) 2023 GELUXRUM. MIT, see data/EngineFixes/Outfit-ReDress-Fix-LICENSE.txt.
#include "Fixes.h"
#include "Outfit.h"
#include "Patch.h"

#include <REX/W32/KERNEL32.h>

namespace
{
	using Update = std::int64_t(RE::AIProcess*, RE::RESET_3D_FLAGS);  // UNVERIFIED: upstream preserves the return register.
	Update* original;

	std::int64_t UpdateModel(RE::AIProcess* a_process, RE::RESET_3D_FLAGS)
	{
		return original(a_process, RE::RESET_3D_FLAGS::kModel);
	}
}

bool Fixes::OutfitRedress()
{
	// kPostLoad sees the old plugin in either load order, even under a renamed DLL.
	const bool loaded = REX::W32::GetModuleHandleA("Outfit-ReDress-Fix.dll") != nullptr;
	const bool registered = F4SE::GetPluginInfo("Outfit-ReDress-Fix") != nullptr;
	const auto call = REL::ID(323782).address() + 0x29;  // UNVERIFIED: upstream RedressIfNeeded call site.
	const auto target = REL::ID(236542).address();       // UNVERIFIED: CommonLibF4 AIProcess::Set3DUpdateFlag.
	const bool vanilla = Patch::Matches(call, { 0xE8 }) && Patch::Target(call) == target;
	switch (Outfit::Decide(loaded, registered, vanilla)) {
	case Outfit::Action::standDown:
		REX::INFO("off: bOutfitRedress because Outfit-ReDress-Fix.dll is loaded");
		return false;
	case Outfit::Action::install:
		return Patch::Call(call, UpdateModel, original);  // UNVERIFIED: only this call, as in upstream.
	default:
		return false;
	}
}
