#include "OldLogs.h"

#include <cstdio>
#include <fstream>
#include <iterator>
#include <string>

namespace
{
	int failures = 0;

	void Check(bool a_ok, const char* a_what)
	{
		if (!a_ok) {
			std::printf("FAILED: %s\n", a_what);
			++failures;
		}
	}

	std::string Read(const std::filesystem::path& a_file)
	{
		std::ifstream file(a_file);
		return { std::istreambuf_iterator<char>(file), {} };
	}
}

int CheckThreadTally();  // ThreadTallyTests.cpp

int main()
{
	const auto folder = std::filesystem::temp_directory_path() / "OldLogsTests";
	std::filesystem::remove_all(folder);
	std::filesystem::create_directories(folder);
	const auto log = folder / "Some.Plugin.log";

	OldLogs::Keep(log);
	Check(std::filesystem::is_empty(folder), "without a log nothing happens");

	for (int start = 1; start <= 8; ++start) {
		OldLogs::Keep(log);
		std::ofstream(log) << start;
	}
	Check(Read(log) == "8", "the newest log keeps its name");
	Check(Read(folder / "Some.Plugin.1.log") == "7", "the one before is number 1");
	Check(Read(folder / "Some.Plugin.5.log") == "3", "the oldest kept is number 5");
	Check(!std::filesystem::exists(folder / "Some.Plugin.6.log"), "older ones are gone");

	std::filesystem::remove(folder / "Some.Plugin.2.log");
	OldLogs::Keep(log);
	Check(Read(folder / "Some.Plugin.2.log") == "7" && Read(folder / "Some.Plugin.3.log") == "5", "a gap is filled before anything is dropped");

	std::filesystem::remove_all(folder);
	return failures + CheckThreadTally();
}
