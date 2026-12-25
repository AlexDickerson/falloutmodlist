#pragma once

// How every plugin here starts. Use Startup::Init in place of F4SE::Init.

#include "OldLogs.h"

#include <BuildCommit.h>  // written by the ironman.plugin rule in f4se/xmake.lua

#include <REX/W32/KERNEL32.h>
#include <REX/W32/OLE32.h>
#include <REX/W32/SHELL32.h>

#include <algorithm>
#include <array>
#include <filesystem>
#include <memory>
#include <optional>
#include <string>
#include <string_view>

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

	// Several copies of the game can run at once for the AI tests (plugins/ai-tests). Each has its number in IRONMAN_COPY,
	// and logs to its own folder there. Empty in a normal game.
	inline std::string CopyFolder()
	{
		std::array<char, 8> text{};
		const auto          length = REX::W32::GetEnvironmentVariableA("IRONMAN_COPY", text.data(), static_cast<std::uint32_t>(text.size()));
		const auto          number = std::string_view(text.data(), length < text.size() ? length : 0);
		if (number.empty() || !std::ranges::all_of(number, [](char c) { return c >= '0' && c <= '9'; })) {
			return {};
		}
		return std::format("AITests/copy-{}/", number);
	}

	// Keeps the logs of earlier game starts, and logs which commit the DLL was built from.
	inline void Init(const F4SE::LoadInterface* a_f4se, F4SE::InitInfo a_info = {})
	{
		// Not InitInfo::logRotate: that closes the game if the old log can't be moved.
		const auto plugin = F4SE::PluginVersionData::GetSingleton();
		const auto folder = LogFolder();
		if (plugin && folder) {
			static const auto name = std::format("{}{}", CopyFolder(), plugin->GetPluginName());
			OldLogs::Keep(*folder / (name + ".log"));
			a_info.logName = name.c_str();
		}
		F4SE::Init(a_f4se, a_info);
		REX::INFO("Build: {}", BUILD_COMMIT);
	}
}
