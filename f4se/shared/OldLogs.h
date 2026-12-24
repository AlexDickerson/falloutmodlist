#pragma once

#include <filesystem>
#include <format>
#include <system_error>

// Moves a log from an earlier game start out of the way: Name.log becomes Name.1.log, Name.1.log becomes Name.2.log and
// so on. Never throws. If a file can't be moved, such as one that is open in another program, that log is just lost.
namespace OldLogs
{
	inline constexpr int KEPT{ 5 };

	inline std::filesystem::path Numbered(const std::filesystem::path& a_file, int a_number)
	{
		auto name = a_file.stem();
		name += std::format(".{}", a_number);
		name += a_file.extension();
		return a_file.parent_path() / name;
	}

	inline void Keep(const std::filesystem::path& a_file)
	{
		std::error_code error;
		if (!std::filesystem::exists(a_file, error)) {
			return;
		}
		// Up to the first free number, or over the oldest.
		int last = 1;
		while (last < KEPT && std::filesystem::exists(Numbered(a_file, last), error)) {
			++last;
		}
		for (int i = last; i > 1; --i) {
			std::filesystem::rename(Numbered(a_file, i - 1), Numbered(a_file, i), error);
		}
		std::filesystem::rename(a_file, Numbered(a_file, 1), error);
	}
}
