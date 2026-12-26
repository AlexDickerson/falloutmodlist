#pragma once

// Counts how often a piece of work ran on the game's thread and how often elsewhere. No game dependency, so it is tested
// without the game.

#include <cstdint>
#include <map>
#include <mutex>
#include <optional>
#include <string>
#include <string_view>

class ThreadTally
{
public:
	struct Count
	{
		std::uint64_t runs{ 0 };
		std::uint64_t elsewhere{ 0 };
	};

	// Returns the count when it is worth a line in the log: at 1, 10, 100, ... runs, and the first time it is elsewhere.
	std::optional<Count> Add(std::string_view a_work, bool a_elsewhere)
	{
		const std::scoped_lock lock{ _mutex };
		const auto             found = _counts.find(a_work);
		auto&                  count = found != _counts.end() ? found->second : _counts.emplace(a_work, Count{}).first->second;
		++count.runs;
		if (a_elsewhere) {
			++count.elsewhere;
		}
		if ((a_elsewhere && count.elsewhere == 1) || IsPowerOfTen(count.runs)) {
			return count;
		}
		return std::nullopt;
	}

private:
	static constexpr bool IsPowerOfTen(std::uint64_t a_number)
	{
		while (a_number >= 10 && a_number % 10 == 0) {
			a_number /= 10;
		}
		return a_number == 1;
	}

	std::mutex                                _mutex;
	std::map<std::string, Count, std::less<>> _counts;
};
