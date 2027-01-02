#include "SmallGuns.h"

#include <cstdio>
#include <filesystem>
#include <fstream>
#include <sstream>

int main()
{
	int        failures = 0;
	const auto check = [&](bool a_ok, const char* a_what) {
		if (!a_ok) {
			std::printf("FAILED: %s\n", a_what);
			++failures;
		}
	};

	std::istringstream file{
		"# comment\r\n\r\nfamily|pistol\r\nfamily|smg\r\n"
		"rifle.esp|000F99|big|Rifle\r\nfallout4.esm|09983B|small pistol|Laser\r\ntoy.esp|0000A1|small|Toy\r\n"
		"odd.esp|0000A1|tiny|Odd\r\nnonsense\r\n"
	};
	std::size_t broken = 0;
	const auto  lists = SmallGuns::Read(file, broken);

	check(lists.IsSmallFamily("pistol") && lists.IsSmallFamily("smg"), "named families are small");
	check(!lists.IsSmallFamily("lmg"), "other families aren't");
	check(lists.guns.size() == 3, "guns with a known size are read");
	check(broken == 2, "an unknown size and a line without fields are counted");
	if (lists.guns.size() == 3) {
		check(lists.guns[0].formID == 0xF99 && SmallGuns::ToSize(lists.guns[0].family) == SmallGuns::Size::kBig, "big");
		check(SmallGuns::ToSize(lists.guns[1].family) == SmallGuns::Size::kSmallPistol, "small pistol");
		check(SmallGuns::ToSize(lists.guns[2].family) == SmallGuns::Size::kSmall, "small");
	}
	const auto plugin = std::filesystem::path{ __FILE__ }.parent_path().parent_path();
	std::ifstream sizes{ plugin / "data/PowerArmorWeapons/F4SE/Plugins/PowerArmorWeapons_SmallGuns.txt" };
	std::ifstream families{ plugin.parent_path().parent_path() / "gunplay/bullet-time/data/GunFamilies/F4SE/Plugins/IronMan_GunFamilies.txt" };
	check(sizes && families, "shipped size and family lists are available");
	const auto shipped = SmallGuns::Read(sizes, broken);
	const auto guns = GunFamilies::Read(families);
	const auto allowed = [&](std::string_view a_plugin, std::uint32_t a_id) {
		for (const auto& gun : shipped.guns) {
			if (gun.plugin == a_plugin && gun.formID == a_id) {
				return SmallGuns::ToSize(gun.family) == SmallGuns::Size::kBig;
			}
		}
		for (const auto& gun : guns) {
			if (gun.plugin == a_plugin && gun.formID == a_id) {
				return !shipped.IsSmallFamily(gun.family);
			}
		}
		return true;
	};
	check(allowed("fallout4.esm", 0x0D1EB0), "stock Gauss Rifle fits power armor");
	check(allowed("f4nvservicerifleredux.esp", 0x0009A4), "Handmade Gauss Rifle fits power armor");
	return failures;
}
