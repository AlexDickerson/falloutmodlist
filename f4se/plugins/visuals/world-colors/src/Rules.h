#pragma once

#include "Saturation.h"

#include <charconv>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

// The list of textures to tone down, and what a line of it does to one level of detail. No game dependency.
//
//   60 | setdressing\boxcar\*
//   40 | terrain\commonwealth\objects\atlas.dds | 0 1792 4096 512
//
// Percent of the color that stays, the path below Data\Textures (\* at the end stands for all files of a folder), and if only a part of the
// texture is meant, its left edge, top edge, width and height in pixels at full size.
namespace ColorRules
{
	struct Area
	{
		int x{ 0 }, y{ 0 }, width{ 0 }, height{ 0 };  // all 0: everything
	};

	// How the game's archives name a file: checksums of its folder and of its name without the extension. Textures from archives
	// reach us with these only.
	struct Id
	{
		std::uint32_t file{ 0 }, folder{ 0 };

		bool operator==(const Id&) const = default;
	};

	struct Rule
	{
		Id   id;
		bool whole{ false };  // every texture of the folder, id.file doesn't count
		int  keep{ 256 };     // of 256
		Area area;
	};

	inline std::string_view Trim(std::string_view a_text)
	{
		constexpr std::string_view blank{ " \t\r\n" };
		const auto                 from = a_text.find_first_not_of(blank);
		return from == std::string_view::npos ? std::string_view{} : a_text.substr(from, a_text.find_last_not_of(blank) - from + 1);
	}

	// The game and mods write paths in several ways: any case, either slash, with or without the folders in front.
	inline std::string Clean(std::string_view a_path)
	{
		std::string path;
		for (const char c : Trim(a_path)) {
			const char next = c == '/' ? '\\' : c >= 'A' && c <= 'Z' ? static_cast<char>(c + 32) : c;
			if (next != '\\' || (!path.empty() && path.back() != '\\')) {
				path += next;
			}
		}
		for (const std::string_view front : { "data\\", "textures\\" }) {
			if (path.starts_with(front)) {
				path.erase(0, front.size());
			}
		}
		return path;
	}

	// CRC-32 that starts at 0 and isn't inverted at the end
	constexpr std::uint32_t Checksum(std::string_view a_text)
	{
		std::uint32_t sum = 0;
		for (const char c : a_text) {
			sum ^= static_cast<std::uint8_t>(c);
			for (int i = 0; i < 8; ++i) {
				sum = sum >> 1 ^ (sum & 1 ? 0xEDB88320u : 0u);
			}
		}
		return sum;
	}

	// Of a path from Clean. Without a name after the last slash it is the folder alone.
	inline Id Identify(std::string_view a_cleanPath)
	{
		const auto  slash = a_cleanPath.rfind('\\');
		std::string folder{ "textures" };
		if (slash != std::string_view::npos) {
			folder += '\\';
			folder += a_cleanPath.substr(0, slash);
			a_cleanPath.remove_prefix(slash + 1);
		}
		return { Checksum(a_cleanPath.substr(0, a_cleanPath.rfind('.'))), Checksum(folder) };
	}

	// Reads whole numbers separated by blanks. False if there is anything else, or not as many.
	template <std::size_t N>
	bool Numbers(std::string_view a_text, std::array<int, N>& a_numbers)
	{
		for (auto& number : a_numbers) {
			a_text = Trim(a_text);
			const auto [end, error] = std::from_chars(a_text.data(), a_text.data() + a_text.size(), number);
			if (error != std::errc{}) {
				return false;
			}
			a_text.remove_prefix(static_cast<std::size_t>(end - a_text.data()));
		}
		return Trim(a_text).empty();
	}

	// False if the line can't be understood
	inline bool Read(std::string_view a_line, Rule& a_rule)
	{
		std::array<std::string_view, 3> parts{};
		std::size_t                     count = 0;
		for (;;) {
			if (count == parts.size()) {
				return false;
			}
			const auto bar = a_line.find('|');
			parts[count++] = Trim(a_line.substr(0, bar));
			if (bar == std::string_view::npos) {
				break;
			}
			a_line.remove_prefix(bar + 1);
		}
		std::array<int, 1> percent{};
		if (count < 2 || !Numbers(parts[0], percent) || percent[0] < 0 || percent[0] > 100) {
			return false;
		}
		a_rule = {};
		a_rule.keep = (percent[0] * 256 + 50) / 100;
		auto path = Clean(parts[1]);
		if (path.ends_with("\\*")) {
			a_rule.whole = true;
			path.pop_back();
		}
		if (path.find('*') != std::string::npos || (!a_rule.whole && !path.ends_with(".dds"))) {
			return false;
		}
		a_rule.id = Identify(path);
		if (count == 3) {
			std::array<int, 4> area{};
			if (!Numbers(parts[2], area) || area[0] < 0 || area[1] < 0 || area[2] <= 0 || area[3] <= 0) {
				return false;
			}
			a_rule.area = { area[0], area[1], area[2], area[3] };
		}
		return true;
	}

	constexpr bool Fits(const Rule& a_rule, const Id& a_id)
	{
		return a_rule.id.folder == a_id.folder && (a_rule.whole || a_rule.id.file == a_id.file);
	}

	struct Level
	{
		std::uint8_t* data;
		std::size_t   rowSize;  // of a row of pixels, or of blocks
		std::size_t   size;
		int           width, height;  // of this level
		int           down;           // how often it was halved from full size
	};

	inline void Apply(const Rule& a_rule, Saturation::Format a_format, const Level& a_level)
	{
		if (a_rule.area.width == 0) {
			Saturation::Apply(a_format, a_level.data, a_level.size, a_rule.keep);
			return;
		}
		const int         unit = Saturation::UnitSize(a_format) == 4 ? 1 : 4;
		const std::size_t bytes = Saturation::UnitSize(a_format);
		if (bytes == 0) {
			return;
		}
		// A block counts if its middle is in the area, so that blocks on the edge of two areas change only once.
		// In very small levels an area can be less than half a block and then keeps its color.
		const int  across = (a_level.width + unit - 1) / unit, down = (a_level.height + unit - 1) / unit;
		const auto range = [&](int a_from, int a_length, int a_units) {
			const int whole = unit << a_level.down;  // pixels at full size
			const int first = (a_from + whole / 2) / whole;
			const int last = (a_from + a_length + whole / 2) / whole;
			return std::pair{ std::min(first, a_units), std::min(last, a_units) };
		};
		const auto [left, right] = range(a_rule.area.x, a_rule.area.width, across);
		const auto [top, bottom] = range(a_rule.area.y, a_rule.area.height, down);
		for (int row = top; row < bottom && left < right; ++row) {
			const auto from = row * a_level.rowSize + left * bytes;
			const auto length = (right - left) * bytes;
			if (from + length <= a_level.size) {
				Saturation::Apply(a_format, a_level.data + from, length, a_rule.keep);
			}
		}
	}
}
