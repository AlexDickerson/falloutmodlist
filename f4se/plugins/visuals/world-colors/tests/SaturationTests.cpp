#include "Rules.h"

#include <cstdio>

namespace
{
	int failed = 0;

	void Check(bool a_ok, const char* a_what)
	{
		if (!a_ok) {
			std::printf("FAILED: %s\n", a_what);
			++failed;
		}
	}

	using Block = std::array<std::uint8_t, 8>;

	Block BC1(std::uint16_t a_first, std::uint16_t a_second, std::uint32_t a_picks)
	{
		Block block{};
		std::memcpy(block.data(), &a_first, 2);
		std::memcpy(block.data() + 2, &a_second, 2);
		std::memcpy(block.data() + 4, &a_picks, 4);
		return block;
	}

	std::uint16_t End(const Block& a_block, int a_end)
	{
		std::uint16_t value;
		std::memcpy(&value, a_block.data() + a_end * 2, 2);
		return value;
	}
}

int main()
{
	using namespace Saturation;

	Check(Tone({ 200, 40, 90 }, 256) == Color{ 200, 40, 90 }, "a full keep changes nothing");
	const auto grey = Tone({ 255, 0, 0 }, 0);
	Check(grey[0] == grey[1] && grey[1] == grey[2], "no keep is grey");
	Check(Tone({ 255, 255, 255 }, 100) == Color{ 255, 255, 255 }, "white stays white");

	// Red over blue has four colors, and so has blue over red in grey: red is brighter
	auto four = BC1(0xF800, 0x001F, 0xE4E4E4E4);
	ToneBC1(four.data(), 0, false);
	Check(End(four, 0) > End(four, 1), "four colors stay four");

	// Red is the higher number but green the brighter color, so the ends have to trade places
	auto traded = BC1(0xF800, 0x07E0, 0xE4E4E4E4);
	ToneBC1(traded.data(), 0, false);
	Check(End(traded, 0) > End(traded, 1), "four colors stay four when the ends trade places");
	Check(traded[4] == (0xE4 ^ 0x55), "and the picks follow");

	// Three colors and transparent: pick 3 has to stay transparent
	auto three = BC1(0x07E0, 0xF800, 0xE4E4E4E4);
	ToneBC1(three.data(), 0, false);
	Check(End(three, 0) <= End(three, 1), "three colors stay three");
	Check(three[4] >> 6 == 3, "transparent stays transparent");

	auto same = BC1(0x8410, 0x8400, 0xFFFFFFFF);
	ToneBC1(same.data(), 0, false);
	Check(End(same, 0) > End(same, 1) || same[4] == 0, "equal ends never turn transparent");

	std::array<std::uint8_t, 16> empty{};
	ToneBC7(empty.data(), 0);
	Check(empty == std::array<std::uint8_t, 16>{}, "an invalid block is left alone");

	std::array<std::uint8_t, 4> pixel{ 10, 20, 200, 77 };  // blue, green, red, alpha
	Apply(Format::kBGRA8, pixel.data(), pixel.size(), 0);
	Check(pixel[0] == pixel[1] && pixel[1] == pixel[2] && pixel[3] == 77, "BGRA");

	Check(ColorRules::Clean("Data\\Textures/SetDressing\\\\A.DDS ") == "setdressing\\a.dds", "paths");
	Check(ColorRules::Checksum("123456789") == 0x2DFD2D88, "checksum");
	const auto id = [](std::string_view a_path) { return ColorRules::Identify(ColorRules::Clean(a_path)); };
	Check(id("Textures\\A\\b.dds") == id("a/B.DDS") && id("a\\b.dds") != id("a\\c.dds") && id("a\\b.dds") != id("c\\b.dds"), "names");
	ColorRules::Rule rule;
	Check(ColorRules::Read("60 | textures\\a\\* ", rule) && rule.whole && rule.keep == 154, "a folder");
	Check(ColorRules::Fits(rule, id("a\\b.dds")) && !ColorRules::Fits(rule, id("ab.dds")) && !ColorRules::Fits(rule, id("a\\b\\c.dds")), "what a folder covers");
	Check(ColorRules::Read("60 | a\\b.dds", rule) && ColorRules::Fits(rule, id("a\\b.dds")) && !ColorRules::Fits(rule, id("a\\c.dds")), "what a file covers");
	Check(!ColorRules::Read("60 | *", rule) && !ColorRules::Read("60 | a\\b*", rule) && !ColorRules::Read("101 | a.dds", rule) && !ColorRules::Read("60 a.dds", rule) && !ColorRules::Read("60 | a.dds | 1 2 3", rule) && !ColorRules::Read("60 | a.dds | 0 0 1 1 | b", rule), "bad lines");

	// Red pixels, the lower right quarter turns grey
	Check(ColorRules::Read("0 | a.dds | 8 8 8 8", rule), "an area");
	for (const int down : { 0, 1 }) {
		const int                 side = 16 >> down;
		std::vector<std::uint8_t> red(side * side * 4);
		for (std::size_t i = 0; i < red.size(); i += 4) {
			red[i] = 255;
		}
		ColorRules::Apply(rule, Format::kRGBA8, { red.data(), static_cast<std::size_t>(side) * 4, red.size(), side, side, down });
		bool right = true;
		for (int y = 0; y < side; ++y) {
			for (int x = 0; x < side; ++x) {
				right &= (red[(y * side + x) * 4 + 1] > 0) == (x >= side / 2 && y >= side / 2);
			}
		}
		Check(right, "only the area changes, at each size");
	}

	return failed;
}
