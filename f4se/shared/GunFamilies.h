#pragma once

// Reads IronMan_GunFamilies.txt, the list of which gun belongs to which family.
// Made by tools/gun-families/build.py. Shared by every plugin that treats gun families differently.

#include <charconv>
#include <cstdint>
#include <istream>
#include <optional>
#include <string>
#include <string_view>
#include <vector>

namespace GunFamilies
{
	inline constexpr const char* FILE_PATH{ "Data\\F4SE\\Plugins\\IronMan_GunFamilies.txt" };

	struct Entry
	{
		std::string   plugin;
		std::uint32_t formID;  // within that plugin
		std::string   family;  // bolt, semi, assault, smg, shotgun, lmg or pistol
	};

	// One line: plugin|form ID in hex|family|name. Nothing for comments, blank and broken lines.
	inline std::optional<Entry> ParseLine(std::string_view a_line)
	{
		if (a_line.empty() || a_line.front() == '#') {
			return std::nullopt;
		}
		const auto next = [&a_line]() {
			const auto end = a_line.find('|');
			const auto field = a_line.substr(0, end);
			a_line.remove_prefix(end == std::string_view::npos ? a_line.size() : end + 1);
			return field;
		};
		const auto plugin = next();
		const auto id = next();
		auto       family = next();
		while (!family.empty() && (family.back() == '\r' || family.back() == ' ')) {
			family.remove_suffix(1);
		}

		std::uint32_t formID = 0;
		const auto    result = std::from_chars(id.data(), id.data() + id.size(), formID, 16);
		if (plugin.empty() || family.empty() || id.empty() || result.ec != std::errc{} || result.ptr != id.data() + id.size()) {
			return std::nullopt;
		}
		return Entry{ std::string(plugin), formID, std::string(family) };
	}

	inline std::vector<Entry> Read(std::istream& a_file)
	{
		std::vector<Entry> entries;
		for (std::string line; std::getline(a_file, line);) {
			if (auto entry = ParseLine(line)) {
				entries.push_back(std::move(*entry));
			}
		}
		return entries;
	}
}
