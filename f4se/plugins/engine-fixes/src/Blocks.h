#pragma once

#include <algorithm>
#include <bitset>
#include <cstdint>
#include <optional>

// Hands out runs of the 65536 node numbers of the game's animation graphs, in units of 128.
class Blocks
{
public:
	static constexpr std::uint32_t UNIT{ 128 };
	static constexpr std::uint32_t UNITS{ 65536 / UNIT };
	static constexpr std::uint32_t FIRST{ 4 };                    // 0 to 511 belong to the graphs of the actors themselves
	static constexpr std::uint32_t LAST{ UNITS - 2 };             // the end holds 65535, which can mean "none"
	static constexpr std::uint32_t TOTAL{ LAST - FIRST + 1 };

	struct Run
	{
		std::uint32_t first;
		std::uint32_t count;

		[[nodiscard]] std::uint32_t Number() const { return first * UNIT; }
	};

	// From the top, as the game does, so that it stays away from the actors' own graphs as long as possible
	std::optional<Run> Take(std::uint32_t a_numbers)
	{
		const auto    count = std::max(1u, (a_numbers + UNIT - 1) / UNIT);
		std::uint32_t run = 0;
		for (auto unit = LAST; unit >= FIRST; --unit) {
			run = _used[unit] ? 0 : run + 1;
			if (run == count) {
				Set({ unit, count }, true);
				return Run{ unit, count };
			}
		}
		return std::nullopt;
	}

	void Give(Run a_run) { Set(a_run, false); }

	[[nodiscard]] std::uint32_t Free() const { return TOTAL - static_cast<std::uint32_t>(_used.count()); }

private:
	void Set(Run a_run, bool a_used)
	{
		for (std::uint32_t i = 0; i < a_run.count; ++i) {
			_used[a_run.first + i] = a_used;
		}
	}

	std::bitset<UNITS> _used;
};
