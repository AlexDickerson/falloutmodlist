#pragma once

#include <array>
#include <cstdint>

namespace Vision
{
	// Match the MCM dropdown. Reject fractional and out-of-range choices.
	constexpr std::array<int, 9> keys{ 0, 'Z', 'B', 'G', 'H', 'K', 'N', 'O', 'X' };

	constexpr int Key(float index)
	{
		for (unsigned i = 0; i < keys.size(); ++i) {
			if (index == static_cast<float>(i)) {
				return keys[i];
			}
		}
		return 0;
	}

	constexpr bool Matches(std::uint32_t source, const std::array<std::uint32_t, 5>& sources, bool removed)
	{
		if (source && !removed) {
			for (const auto id : sources) {
				if (id == source) {
					return true;
				}
			}
		}
		return false;
	}

	struct Choice
	{
		bool enabled{ true };

		bool Press(bool worn)
		{
			if (worn) {
				enabled = !enabled;
			}
			return worn;
		}

		void Restore(std::uint32_t version, std::uint32_t size, std::uint32_t value)
		{
			enabled = !(version == 1 && size == sizeof(value) && value == 0);
		}
	};
}
