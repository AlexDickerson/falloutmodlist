#pragma once

// How every plugin here starts. Use Startup::Init in place of F4SE::Init.

#include "OldLogs.h"

#include <BuildCommit.h>  // written by the ironman.plugin rule in f4se/xmake.lua

#include <REX/W32/OLE32.h>
#include <REX/W32/SHELL32.h>

#include <filesystem>
#include <memory>
#include <optional>

namespace Startup
{
	// Where F4SE and all its plugins put their logs.
	inline std::optional<std::filesystem::path> LogFolder()
	{
		wchar_t*   documents{ nullptr };
		const auto result = REX::W32::SHGetKnownFolderPath(REX::W32::FOLDERID_Documents, REX::W32::KF_FLAG_DEFAULT, nullptr, &documents);
		const std::unique_ptr<wchar_t[], decltype(&REX::W32::CoTaskMemFree)> owner(documents, REX::W32::CoTaskMemFree);
		if (result != 0 || !documents) {
			return std::nullopt;
		}
		return std::filesystem::path(documents) / "My Games" / "Fallout4" / "F4SE";
	}

	// Keeps the logs of earlier game starts, and logs which commit the DLL was built from.
	inline void Init(const F4SE::LoadInterface* a_f4se, F4SE::InitInfo a_info = {})
	{
		// Not InitInfo::logRotate: that closes the game if the old log can't be moved.
		const auto plugin = F4SE::PluginVersionData::GetSingleton();
		const auto folder = LogFolder();
		if (plugin && folder) {
			OldLogs::Keep(*folder / std::format("{}.log", plugin->GetPluginName()));
		}
		F4SE::Init(a_f4se, a_info);
		REX::INFO("Build: {}", BUILD_COMMIT);
	}
}
