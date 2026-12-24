#pragma once

// Reads IronMan_ModCredits.txt, which says what mod and author an item comes from.
// Made by tools/mod-credits/build.py. Shared by every plugin that shows it. Base game items have no entry.

#include <charconv>
#include <cstdint>
#include <istream>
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
		Credit                       credit;
	};

	// One line: plugin|* or form ID in hex|mod|author|short author. Nothing for comments, blank and broken lines.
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
			std::uint32_t formID = 0;
			const auto    result = std::from_chars(id.data(), id.data() + id.size(), formID, 16);
			if (id.empty() || result.ec != std::errc{} || result.ptr != id.data() + id.size()) {
				return std::nullopt;
			}
			entry.formID = formID;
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
			for (std::string line; std::getline(a_file, line);) {
				auto entry = ParseLine(line);
				if (!entry) {
					continue;
				}
				const std::optional<std::uint32_t> first = a_firstID(entry->plugin);
				if (!first) {
					continue;
				}
				if (entry->formID) {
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
			// Light plugins share the index FE and have three more digits of their own.
			const auto it = plugins.find(a_formID & (a_formID >> 24 == 0xFE ? 0xFFFFF000 : 0xFF000000));
			return it != plugins.end() ? &it->second : nullptr;
		}

	private:
		std::unordered_map<std::uint32_t, Credit> plugins;
		std::unordered_map<std::uint32_t, Credit> records;
	};
}
