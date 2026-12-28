#pragma once

// What doesn't need the game: which shapes are a laser beam, which key a setting means, and when to look at the gun again.

#include <algorithm>
#include <array>
#include <cstddef>
#include <cstdint>
#include <string_view>

namespace Rules
{
	// The places in the MCM dropdowns.
	inline constexpr std::array<std::int32_t, 19> KEYS{
		0, 'B', 'F', 'G', 'H', 'K', 'L', 'N', 'O', 'P', 'U', 'V', 'X', 'Y', 'Z',
		0x14, 0xA4, 0xA2, 0xA0  // Caps Lock, left Alt, left Ctrl, left Shift
	};

	constexpr std::int32_t KeyCode(float a_place)
	{
		return a_place >= 0.0f && a_place < static_cast<float>(KEYS.size()) ? KEYS[static_cast<std::size_t>(a_place)] : 0;
	}

	// The beam and the dot. Nearly all guns use the base game's names. The lens, the case and the sights have others.
	constexpr bool IsBeam(std::string_view a_name)
	{
		constexpr std::array<std::string_view, 5> STARTS{ "LaserSightBeam", "LaserSightDot", "_LaserBeam", "_LaserDot", "BeamL:" };
		return std::ranges::any_of(STARTS, [&](std::string_view a_start) { return a_name.starts_with(a_start); });
	}

	// One author's guns have the beam as a plain cylinder. Its dot has the name of a night sight's, so it only counts
	// right next to such a beam.
	constexpr bool IsCylinderBeam(std::string_view a_name) { return a_name == "Cylinder.003_Cylinder.003_None"; }
	constexpr bool IsCylinderDot(std::string_view a_name) { return a_name == "TritiumDot019:0"; }

	// The game can rebuild a gun at any time, which brings its light and beam back to how the mod made them.
	class Recheck
	{
	public:
		static constexpr float SECONDS{ 0.25f };

		bool Due(float a_seconds, bool a_changed)
		{
			age += a_seconds;
			if (!a_changed && age < SECONDS) {
				return false;
			}
			age = 0.0f;
			return true;
		}

	private:
		float age{ 0.0f };
	};
}
