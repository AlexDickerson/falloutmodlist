#pragma once

#include <charconv>
#include <cstdint>
#include <mutex>
#include <optional>
#include <string_view>
#include <system_error>
#include <unordered_map>

// Which guns fire their bursts at another speed, and how a gun's speed is changed and put back. Knows nothing
// about the game, so it is tested without it.
namespace Rates
{
	// One line of the list: plugin|record in hex|how many times as fast as full auto.
	struct Line
	{
		std::string_view plugin;
		std::uint32_t    record;
		float            factor;
	};

	inline std::optional<Line> Parse(std::string_view a_line)
	{
		while (!a_line.empty() && (a_line.back() == '\r' || a_line.back() == ' ')) {
			a_line.remove_suffix(1);
		}
		const auto first = a_line.find('|');
		const auto last = a_line.rfind('|');
		if (a_line.starts_with('#') || first == std::string_view::npos || first == 0 || first == last) {
			return std::nullopt;
		}
		Line       line{ a_line.substr(0, first), 0, 0.0f };
		const auto read = [](std::string_view a_text, auto& a_value, auto... a_base) {
			const auto end = a_text.data() + a_text.size();
			const auto result = std::from_chars(a_text.data(), end, a_value, a_base...);
			return result.ec == std::errc{} && result.ptr == end;
		};
		if (!read(a_line.substr(first + 1, last - first - 1), line.record, 16) || !read(a_line.substr(last + 1), line.factor) ||
			!(line.factor >= 0.1f && line.factor <= 10.0f)) {
			return std::nullopt;
		}
		return line;
	}

	// The speed a gun should have. The game keeps it in the gun's own data, which lasts until the gun is built
	// anew, so what it was before is remembered and a raised speed is never raised again.
	class Speeds
	{
	public:
		float Apply(const void* a_gun, float a_now, float a_factor)
		{
			const std::scoped_lock lock{ mutex };
			const auto             it = changed.find(a_gun);
			const float            own = it != changed.end() && it->second.set == a_now ? it->second.own : a_now;
			if (a_factor == 1.0f) {
				if (it != changed.end()) {
					changed.erase(it);
				}
				return own;
			}
			const float set = own * a_factor;
			changed[a_gun] = { own, set };
			return set;
		}

	private:
		struct Changed
		{
			float own;
			float set;
		};

		std::mutex                               mutex;
		std::unordered_map<const void*, Changed> changed;
	};
}
