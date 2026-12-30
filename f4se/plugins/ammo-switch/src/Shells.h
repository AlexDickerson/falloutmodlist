#pragma once

#include <charconv>
#include <cstdint>
#include <istream>
#include <string>
#include <string_view>
#include <vector>

// Reads AmmoSwitch_Shells.txt: "[name]" starts a group of shells that fit the same guns, and each line after it is
// "plugin|form ID|pellets". Knows nothing about the game, so it is tested without it.
namespace Shells
{
	struct Entry
	{
		std::string   plugin;
		std::uint32_t form{ 0 };
		int           pellets{ 0 };

		bool operator==(const Entry&) const = default;
	};

	inline std::vector<std::vector<Entry>> Read(std::istream& a_file)
	{
		std::vector<std::vector<Entry>> groups;
		for (std::string text; std::getline(a_file, text);) {
			std::string_view line{ text };
			if (line.ends_with('\r')) {
				line.remove_suffix(1);
			}
			if (line.starts_with('[')) {
				groups.emplace_back();
				continue;
			}
			const auto first = line.find('|');
			const auto second = first == std::string_view::npos ? first : line.find('|', first + 1);
			if (line.starts_with('#') || second == std::string_view::npos || first == 0 || groups.empty()) {
				continue;
			}
			Entry      entry{ std::string{ line.substr(0, first) } };
			const auto number = [](std::string_view a_text, auto& a_out, int a_base) {
				const auto result = std::from_chars(a_text.data(), a_text.data() + a_text.size(), a_out, a_base);
				return result.ec == std::errc{} && result.ptr == a_text.data() + a_text.size();
			};
			if (number(line.substr(first + 1, second - first - 1), entry.form, 16) && number(line.substr(second + 1), entry.pellets, 10) &&
				entry.pellets >= 1 && entry.pellets <= 100) {
				groups.back().push_back(std::move(entry));
			}
		}
		return groups;
	}
}
