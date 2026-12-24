#pragma once

#include <filesystem>
#include <string_view>

// One tab-separated file per game start. Hits arrive on several threads.
namespace HitLog
{
	bool Open(const std::filesystem::path& a_path, std::string_view a_header);
	void Write(std::string_view a_line);
}
