#pragma once

#include <cstdint>
#include <utility>

// A count followed by weapon/mode pairs. Resolve only forms still in the load order.
namespace SavedChoices
{
	inline constexpr std::uint32_t LIMIT{ 65536 };

	template <class Stream, class Map, class Decode>
	bool Read(const Stream& a_save, std::uint32_t a_length, Map& a_choices, Decode a_decode)
	{
		a_choices.clear();
		std::uint32_t count = 0;
		if (a_save.ReadRecordData(count) != sizeof(count) || count > LIMIT ||
			a_length != sizeof(count) + count * (sizeof(std::uint32_t) + sizeof(std::uint8_t))) {
			return false;
		}
		Map loaded;
		for (; count > 0; --count) {
			std::uint32_t weapon = 0;
			std::uint8_t mode = 0;
			if (a_save.ReadRecordData(weapon) != sizeof(weapon) || a_save.ReadRecordData(mode) != sizeof(mode)) {
				return false;
			}
			if (const auto newWeapon = a_save.ResolveFormID(weapon)) {
				loaded[*newWeapon] = a_decode(mode);
			}
		}
		a_choices = std::move(loaded);
		return true;
	}
}
