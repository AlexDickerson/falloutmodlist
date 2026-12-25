#pragma once

// Reads PowerArmorWeapons_SmallGuns.txt: which guns are made for human hands. No game types, so it is tested without the game.

#include <GunFamilies.h>

#include <istream>
#include <set>
#include <string>
#include <string_view>
#include <vector>

namespace SmallGuns
{
	inline constexpr const char* FILE_PATH{ "Data\\F4SE\\Plugins\\PowerArmorWeapons_SmallGuns.txt" };

	enum class Size
	{
		kBig,          // can be used in power armor
		kSmall,        // can't
		kSmallPistol,  // can't, unless a stock makes it a rifle
	};

	struct Lists
	{
		std::set<std::string, std::less<>> families;  // small unless a line of its own says otherwise
		std::vector<GunFamilies::Entry>    guns;      // here, the family is the size

		bool IsSmallFamily(std::string_view a_family) const { return families.contains(a_family); }
	};

	inline Size ToSize(std::string_view a_word)
	{
		return a_word == "small" ? Size::kSmall : a_word == "small pistol" ? Size::kSmallPistol : Size::kBig;
	}

	// "family|smg" or "plugin.esp|00ABCD|small|name". Anything else is skipped and counted.
	inline Lists Read(std::istream& a_file, std::size_t& a_broken)
	{
		constexpr std::string_view FAMILY{ "family|" };

		Lists lists;
		for (std::string line; std::getline(a_file, line);) {
			while (!line.empty() && (line.back() == '\r' || line.back() == ' ')) {
				line.pop_back();
			}
			if (line.empty() || line.front() == '#') {
				continue;
			}
			if (line.starts_with(FAMILY)) {
				lists.families.insert(line.substr(FAMILY.size()));
			} else if (auto gun = GunFamilies::ParseLine(line); gun && (gun->family == "big" || ToSize(gun->family) != Size::kBig)) {
				lists.guns.push_back(std::move(*gun));
			} else {
				++a_broken;
			}
		}
		return lists;
	}
}
