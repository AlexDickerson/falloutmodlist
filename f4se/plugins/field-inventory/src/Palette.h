#pragma once

// Recolors materials for PrismaUI. The game colors some guns, such as the 10mm pistol, from a palette: the green of
// the color texture picks the column and the material picks the row. PrismaUI shows the bare texture, which is
// nearly white. So a finished texture is made once, and a copy of the material that uses it. No game dependency
// here, so it is tested without the game; Bake.cpp makes the picture.

#include "Parts.h"

namespace Palette
{
	using Parts::Bytes;

	struct Material
	{
		std::string color;
		std::string palette;
		float       row{ 0 };  // 0 is the top of the palette, 1 the bottom
	};

	constexpr std::size_t NAMES{ 57 + 5 + 1 };  // where the texture names start, after the flag for the palette

	// Nothing if the material doesn't use a palette, or isn't in the version that the game's own files have.
	inline std::optional<Material> Read(Bytes a_file)
	{
		Parts::Reader in{ a_file };
		if (in.text(4) != "BGSM") {
			return std::nullopt;
		}
		const auto version = in.get<std::uint32_t>();
		in.take(NAMES - 8 - 1);
		const auto on = in.get<std::uint8_t>();
		auto       names = in.texts(4);  // color, normal, specular, palette
		if (!in.ok || version < 1 || version > 2 || !on || names[0].empty() || names[3].empty() || a_file.size() < in.position() + 5) {
			return std::nullopt;
		}
		Material out{ std::move(names[0]), std::move(names[3]) };
		std::memcpy(&out.row, a_file.data() + a_file.size() - 5, sizeof(out.row));  // followed by one flag
		return std::isfinite(out.row) ? std::optional{ std::move(out) } : std::nullopt;
	}

	// A copy of a material that Read accepted, with another color texture and no palette.
	inline std::vector<std::uint8_t> WithColor(Bytes a_file, std::string_view a_texture)
	{
		Parts::Reader in{ a_file, NAMES };
		in.text();
		const auto middle = in.position();
		in.texts(2);
		const auto palette = in.position();
		in.text();
		const auto rest = in.position();
		if (!in.ok) {
			return {};
		}

		std::vector<std::uint8_t> out(a_file.begin(), a_file.begin() + NAMES);
		out.back() = 0;
		const auto text = [&](std::string_view a_text) {
			const auto size = static_cast<std::uint32_t>(a_text.size() + 1);
			for (int shift = 0; shift < 32; shift += 8) {
				out.push_back(static_cast<std::uint8_t>(size >> shift));
			}
			out.insert(out.end(), a_text.begin(), a_text.end());
			out.push_back(0);
		};
		text(a_texture);
		out.insert(out.end(), a_file.begin() + middle, a_file.begin() + palette);
		text("");
		out.insert(out.end(), a_file.begin() + rest, a_file.end());
		return out;
	}

	// Another row of the palette, for a material that Read accepted.
	inline void SetRow(std::vector<std::uint8_t>& a_file, float a_row)
	{
		std::memcpy(a_file.data() + a_file.size() - 5, &a_row, sizeof(a_row));
	}

	// The name PrismaUI looks a material up by when it swaps one for another.
	inline std::string SwapKey(std::string_view a_material)
	{
		std::string out{ a_material };
		for (auto& c : out) {
			c = c == '\\' ? '/' : c >= 'A' && c <= 'Z' ? static_cast<char>(c - 'A' + 'a') : c;
		}
		constexpr std::string_view folder{ "materials/" };
		if (out.starts_with(folder)) {
			out.erase(0, folder.size());
		}
		return out;
	}

	// RGBA pixels, four bytes each, as a DDS file with all its smaller sizes.
	inline std::vector<std::uint8_t> WriteDds(std::vector<std::uint8_t> a_pixels, std::uint32_t a_width, std::uint32_t a_height)
	{
		std::uint32_t levels = 1;
		while ((std::max(a_width, a_height) >> levels) > 0) {
			++levels;
		}
		std::array<std::uint32_t, 32> header{};
		header[0] = 0x20534444;  // "DDS "
		header[1] = 124;
		header[2] = 0x2100F;  // has a size, a pitch, a format and smaller sizes
		header[3] = a_height;
		header[4] = a_width;
		header[5] = a_width * 4;
		header[7] = levels;
		header[19] = 32;
		header[20] = 0x41;  // RGB with alpha
		header[22] = 32;
		header[23] = 0x000000FF;
		header[24] = 0x0000FF00;
		header[25] = 0x00FF0000;
		header[26] = 0xFF000000;
		header[27] = 0x401008;  // a texture with smaller sizes

		std::vector<std::uint8_t> out(sizeof(header));
		std::memcpy(out.data(), header.data(), sizeof(header));
		for (std::uint32_t level = 0;; ++level) {
			out.insert(out.end(), a_pixels.begin(), a_pixels.end());
			if (level + 1 == levels) {
				return out;
			}
			const auto                width = std::max(a_width / 2, 1u);
			const auto                height = std::max(a_height / 2, 1u);
			std::vector<std::uint8_t> half(std::size_t{ width } * height * 4);
			for (std::uint32_t y = 0; y < height; ++y) {
				for (std::uint32_t x = 0; x < width; ++x) {
					for (std::uint32_t c = 0; c < 4; ++c) {
						const auto at = [&](std::uint32_t a_x, std::uint32_t a_y) {
							return a_pixels[(std::size_t{ std::min(a_y, a_height - 1) } * a_width + std::min(a_x, a_width - 1)) * 4 + c];
						};
						const int sum = at(x * 2, y * 2) + at(x * 2 + 1, y * 2) + at(x * 2, y * 2 + 1) + at(x * 2 + 1, y * 2 + 1);
						half[(std::size_t{ y } * width + x) * 4 + c] = static_cast<std::uint8_t>((sum + 2) / 4);
					}
				}
			}
			a_pixels = std::move(half);
			a_width = width;
			a_height = height;
		}
	}
}
