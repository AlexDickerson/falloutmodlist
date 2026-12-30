#pragma once

#include <array>
#include <cstdint>

namespace SuitParts
{
	// Torso, head, left arm, right arm, left leg, right leg, as in Damage Threshold. The last two are for extras such as belts.
	inline constexpr std::uint32_t ZONES{ 8 };
	inline constexpr std::uint32_t BODY_ZONES{ 6 };
	inline constexpr std::uint32_t OPTIONS{ 32 };

	// The position is part of the keyword's ID, so new ones go last.
	inline constexpr std::array TIERS{ 0.0f, 10.0f, 30.0f, 50.0f, 20.0f, 40.0f };

	using Protection = std::array<float, BODY_ZONES>;

	inline bool ApplyProtection(std::uint32_t n, Protection& a_protection)
	{
		if (n < BODY_ZONES * 8 && n % 8 < TIERS.size()) {
			a_protection[n / 8] = TIERS[n % 8];
			return true;
		}
		return false;
	}

	inline std::uint16_t PartIndex(std::uint32_t id, std::uint32_t firstPart)
	{
		return id - firstPart < ZONES * OPTIONS ? static_cast<std::uint16_t>(1 + id - firstPart) : 0;
	}

	inline std::uint32_t ZoneOf(std::uint16_t a_index) { return (a_index - 1u) / OPTIONS; }
}
