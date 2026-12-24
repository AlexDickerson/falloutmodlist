#include "Palette.h"

#include <cstdio>

int PaletteTests()
{
	using namespace Palette;
	int        failures = 0;
	const auto check = [&](bool a_ok, const char* a_what) {
		if (!a_ok) {
			std::printf("FAILED: palette, %s\n", a_what);
			++failures;
		}
	};
	const auto material = [](std::uint8_t a_version, bool a_on, const char* a_palette) {
		std::vector<std::uint8_t> out{ 'B', 'G', 'S', 'M', a_version, 0, 0, 0 };
		out.resize(NAMES);
		out.back() = a_on;
		for (const std::string_view name : { "Guns/a_d.dds", "b.dds", "", a_palette, "e.dds" }) {
			out.insert(out.end(), { static_cast<std::uint8_t>(name.size() + 1), 0, 0, 0 });
			out.insert(out.end(), name.begin(), name.end());
			out.push_back(0);
		}
		out.insert(out.end(), { 0, 0, 0, 0x3F, 0 });  // row 0.5
		return out;
	};

	const auto file = material(2, true, "p.dds");
	const auto read = Read(file);
	check(read && read->color == "Guns/a_d.dds" && read->palette == "p.dds" && read->row == 0.5f, "read");
	check(!Read(material(2, false, "p.dds")) && !Read(material(2, true, "")) && !Read(material(20, true, "p.dds")) && !Read({}), "not from a palette");
	for (std::size_t size = 0; size < file.size(); ++size) {
		Read(Bytes{ file }.first(size));  // cut off anywhere: must not read past the end
		WithColor(Bytes{ file }.first(size), "x");
	}

	const auto copy = WithColor(file, "FieldInventory/new.dds");
	check(!Read(copy) && Parts::ReadMaterial(copy) == Parts::Material::kPlain, "copy without a palette");
	Parts::Reader in{ copy, NAMES };
	const auto    names = in.texts(5);
	check(in.ok && names[0] == "FieldInventory/new.dds" && names[1] == "b.dds" && names[3].empty() && names[4] == "e.dds" && in.position() + 5 == copy.size(), "the rest stays");

	check(SwapKey("Materials\\Weapons\\10mmPistol\\10mmPistol.BGSM") == "weapons/10mmpistol/10mmpistol.bgsm", "name with the folder");
	check(SwapKey("Weapons/a.bgsm") == "weapons/a.bgsm", "name without the folder");

	const auto dds = WriteDds({ 0, 0, 0, 255, 100, 0, 0, 255, 0, 40, 0, 255, 0, 0, 8, 255, 20, 20, 20, 0, 40, 40, 40, 0, 0, 0, 0, 0, 0, 0, 0, 0 }, 4, 2);
	check(dds.size() == 128 + (8 + 2 + 1) * 4 && dds[28] == 3 && dds[16] == 4 && dds[12] == 2, "sizes");
	check(dds[128 + 32] == 40 && dds[128 + 32 + 3] == 128, "smaller size");
	return failures;
}
