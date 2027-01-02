#pragma once

// Reads IronMan_ModCredits.txt, which says what mod and author an item comes from.
// Made by tools/mod-credits/build.py. Shared by every plugin that shows it. Base game items have no entry.

#include <charconv>
#include <cstdint>
#include <istream>
#include <map>
#include <optional>
#include <string>
#include <string_view>
#include <unordered_map>
#include <utility>

namespace ModCredits
{
	inline constexpr const char* FILE_PATH{ "Data\\F4SE\\Plugins\\IronMan_ModCredits.txt" };

	struct Credit
	{
		std::string mod;
		std::string author;       // everyone the mod page names
		std::string shortAuthor;  // for narrow places, "FX0x01, F34R and others"
	};

	struct Entry
	{
		std::string                  plugin;
		std::optional<std::uint32_t> formID;  // within that plugin; nothing means the whole plugin
		std::uint32_t                lastID{ 0 };  // the end of a range, or the same as formID
		Credit                       credit;
	};

	// One line: plugin|* or form ID in hex or a range of them, 17000-17FFF|mod|author|short author. Nothing for comments, blank and broken lines.
	inline std::optional<Entry> ParseLine(std::string_view a_line)
	{
		if (a_line.empty() || a_line.front() == '#') {
			return std::nullopt;
		}
		if (a_line.back() == '\r') {
			a_line.remove_suffix(1);
		}
		const auto next = [&a_line]() {
			const auto end = a_line.find('|');
			const auto field = a_line.substr(0, end);
			a_line.remove_prefix(end == std::string_view::npos ? a_line.size() : end + 1);
			return field;
		};
		Entry entry;
		entry.plugin = next();
		const auto id = next();
		entry.credit.mod = next();
		entry.credit.author = next();
		entry.credit.shortAuthor = next();
		if (entry.plugin.empty() || entry.credit.shortAuthor.empty()) {
			return std::nullopt;
		}
		if (id != "*") {
			const auto number = [](std::string_view a_text) -> std::optional<std::uint32_t> {
				std::uint32_t value = 0;
				const auto    result = std::from_chars(a_text.data(), a_text.data() + a_text.size(), value, 16);
				return !a_text.empty() && result.ec == std::errc{} && result.ptr == a_text.data() + a_text.size() ? std::optional(value) : std::nullopt;
			};
			const auto dash = id.find('-');
			const auto first = number(id.substr(0, dash));
			const auto last = dash == std::string_view::npos ? first : number(id.substr(dash + 1));
			if (!first || !last || *last < *first) {
				return std::nullopt;
			}
			entry.formID = first;
			entry.lastID = *last;
		}
		return entry;
	}

	class Table
	{
	public:
		// a_firstID gives the form ID that record 0 of a plugin has in this load order, or nothing if it isn't loaded.
		// Returns how many plugins were found.
		template <class F>
		std::size_t Load(std::istream& a_file, F a_firstID)
		{
			plugins.clear();
			records.clear();
			ranges.clear();
			for (std::string line; std::getline(a_file, line);) {
				auto entry = ParseLine(line);
				if (!entry) {
					continue;
				}
				const std::optional<std::uint32_t> first = a_firstID(entry->plugin);
				if (!first) {
					continue;
				}
				if (entry->formID && entry->lastID != *entry->formID) {
					ranges.insert_or_assign(*first + *entry->formID, Range{ *first + entry->lastID, std::move(entry->credit) });
				} else if (entry->formID) {
					records.insert_or_assign(*first + *entry->formID, std::move(entry->credit));
				} else {
					plugins.insert_or_assign(*first, std::move(entry->credit));
				}
			}
			return plugins.size();
		}

		// Null for the base game, items made while playing and mods without a known author.
		const Credit* Find(std::uint32_t a_formID) const
		{
			if (const auto it = records.find(a_formID); it != records.end()) {
				return &it->second;
			}
			// The last range that starts at or before the record. Ranges don't overlap.
			if (auto it = ranges.upper_bound(a_formID); it != ranges.begin() && a_formID <= (--it)->second.last) {
				return &it->second.credit;
			}
			// Light plugins share the index FE and have three more digits of their own.
			const auto it = plugins.find(a_formID & (a_formID >> 24 == 0xFE ? 0xFFFFF000 : 0xFF000000));
			return it != plugins.end() ? &it->second : nullptr;
		}

	private:
		struct Range
		{
			std::uint32_t last;
			Credit        credit;
		};

		std::unordered_map<std::uint32_t, Credit> plugins;
		std::unordered_map<std::uint32_t, Credit> records;
		std::map<std::uint32_t, Range>            ranges;  // by first record
	};
}
