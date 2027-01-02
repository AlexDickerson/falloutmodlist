#pragma once

#include <charconv>
#include <cstdint>
#include <istream>
#include <optional>
#include <string>
#include <string_view>
#include <unordered_map>
#include <unordered_set>

// How fast an automatic gun really fires. Knows nothing about the game, so it can be tested without it.
namespace FireRate
{
	inline constexpr const char* FILE_PATH{ "Data\\F4SE\\Plugins\\IronMan_FireRates.txt" };
	inline constexpr const char* AUTOMATIC_GUNS_PATH{ "Data\\F4SE\\Plugins\\IronMan_AutomaticGuns.txt" };

	// The Creation Kit gives nearly every automatic gun a firing animation of 2.2 seconds, and the game takes it for 20 shots.
	inline constexpr float STANDARD{ 20.0f / 2.2f };

	template <class T, class... Format>
	bool Read(std::string_view a_text, T& a_value, Format... a_format)
	{
		const auto end = a_text.data() + a_text.size();
		const auto result = std::from_chars(a_text.data(), end, a_value, a_format...);
		return result.ec == std::errc{} && result.ptr == end;
	}

	// Shots per second of a gun's own firing animation, before the gun's speed.
	class Table
	{
	public:
		// One gun per line: plugin|form ID in hex|shots per second. Comments, blank and broken lines are skipped.
		// a_firstID gives the form ID that record 0 of a plugin has in this load order, or nothing if it isn't loaded.
		template <class F>
		void Load(std::istream& a_file, F a_firstID)
		{
			rates.clear();
			for (std::string line; std::getline(a_file, line);) {
				if (line.ends_with('\r')) {
					line.pop_back();
				}
				const auto first = line.find('|');
				const auto second = first == std::string::npos ? first : line.find('|', first + 1);
				if (line.starts_with('#') || second == std::string::npos) {
					continue;
				}
				const std::string_view text{ line };
				std::uint32_t          record = 0;
				float                  rate = 0.0f;
				if (!Read(text.substr(first + 1, second - first - 1), record, 16) || !Read(text.substr(second + 1), rate) || !(rate > 0.0f)) {
					continue;
				}
				if (const std::optional<std::uint32_t> base = a_firstID(line.substr(0, first))) {
					rates.insert_or_assign(*base + record, rate);
				}
			}
		}

		float Of(std::uint32_t a_formID) const
		{
			const auto it = rates.find(a_formID);
			return it != rates.end() ? it->second : STANDARD;
		}

		std::size_t Size() const { return rates.size(); }

	private:
		std::unordered_map<std::uint32_t, float> rates;
	};

	// The guns that can have an automatic or burst receiver. They count as automatic whichever receiver or mode is on.
	class AutomaticGuns
	{
	public:
		// One gun per line: plugin|form ID in hex|anything. The rest is as for Table::Load.
		template <class F>
		void Load(std::istream& a_file, F a_firstID)
		{
			guns.clear();
			for (std::string line; std::getline(a_file, line);) {
				const auto    first = line.find('|');
				const auto    second = first == std::string::npos ? first : line.find('|', first + 1);
				std::uint32_t record = 0;
				if (line.starts_with('#') || second == std::string::npos || !Read(std::string_view{ line }.substr(first + 1, second - first - 1), record, 16)) {
					continue;
				}
				if (const std::optional<std::uint32_t> base = a_firstID(line.substr(0, first))) {
					guns.insert(*base + record);
				}
			}
		}

		bool Contains(std::uint32_t a_formID) const { return guns.contains(a_formID); }

		std::size_t Size() const { return guns.size(); }

	private:
		std::unordered_set<std::uint32_t> guns;
	};
}
