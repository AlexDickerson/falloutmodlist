#pragma once

#include <charconv>
#include <cstdint>
#include <string_view>
#include <system_error>
#include <vector>

// The setting that names the sound for switching. Knows nothing about the game, so it is tested without it.
namespace SoundList
{
	struct Sound
	{
		std::string_view plugin;
		std::uint32_t    record;
	};

	// plugin|record in hex, separated by commas. An entry that can't be read is left out.
	inline std::vector<Sound> Parse(std::string_view a_text)
	{
		const auto trim = [](std::string_view a_part) {
			while (!a_part.empty() && a_part.front() == ' ') {
				a_part.remove_prefix(1);
			}
			while (!a_part.empty() && a_part.back() == ' ') {
				a_part.remove_suffix(1);
			}
			return a_part;
		};

		std::vector<Sound> sounds;
		while (!a_text.empty()) {
			const auto comma = a_text.find(',');
			const auto entry = a_text.substr(0, comma);
			a_text = comma == std::string_view::npos ? std::string_view{} : a_text.substr(comma + 1);

			const auto bar = entry.find('|');
			if (bar == std::string_view::npos) {
				continue;
			}
			Sound      sound{ trim(entry.substr(0, bar)), 0 };
			const auto record = trim(entry.substr(bar + 1));
			const auto end = record.data() + record.size();
			const auto result = std::from_chars(record.data(), end, sound.record, 16);
			if (!sound.plugin.empty() && result.ec == std::errc{} && result.ptr == end) {
				sounds.push_back(sound);
			}
		}
		return sounds;
	}
}
