#pragma once

#include <cstdint>
#include <utility>

// A count followed by weapon/ammo pairs. Resolve only forms still in the load order.
namespace SavedChoices
{
	inline constexpr std::uint32_t LIMIT{ 65536 };

	template <class Stream, class Map>
	bool Read(const Stream& a_save, std::uint32_t a_length, Map& a_choices)
	{
		a_choices.clear();
		std::uint32_t count = 0;
		if (a_save.ReadRecordData(count) != sizeof(count) || count > LIMIT ||
			a_length != sizeof(count) + count * (sizeof(std::uint32_t) + sizeof(std::uint32_t))) {
			return false;
		}
		Map loaded;
		for (; count > 0; --count) {
			std::uint32_t weapon = 0;
			std::uint32_t ammo = 0;
			if (a_save.ReadRecordData(weapon) != sizeof(weapon) || a_save.ReadRecordData(ammo) != sizeof(ammo)) {
				return false;
			}
			const auto newWeapon = a_save.ResolveFormID(weapon);
			const auto newAmmo = a_save.ResolveFormID(ammo);
			if (newWeapon && newAmmo) {
				loaded[*newWeapon] = *newAmmo;
			}
		}
		a_choices = std::move(loaded);
		return true;
	}
}
