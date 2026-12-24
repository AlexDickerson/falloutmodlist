#include "HitLog.h"

#include <OldLogs.h>

#include <fstream>
#include <mutex>

namespace HitLog
{
	namespace
	{
		std::mutex    lock;
		std::ofstream file;
	}

	bool Open(const std::filesystem::path& a_path, std::string_view a_header)
	{
		std::lock_guard guard(lock);
		OldLogs::Keep(a_path);
		file.open(a_path, std::ios::trunc);
		file << a_header << std::endl;
		return file.good();
	}

	void Write(std::string_view a_line)
	{
		std::lock_guard guard(lock);
		// flushed each time, so a crash doesn't lose the hits before it
		file << a_line << std::endl;
	}
}
