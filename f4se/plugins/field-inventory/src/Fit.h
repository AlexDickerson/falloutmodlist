#pragma once

#include <charconv>
#include <cstdint>
#include <optional>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

// Weapon mods that don't go together on a gun, such as a barrel that doesn't take a handguard. A file says so:
// {"misfits":[["Plugin.esp|0x810","Other.esp|0x811"],...]}
namespace Fit
{
	using Ref = std::pair<std::string, std::uint32_t>;  // plugin and form ID inside it

	inline std::optional<Ref> ParseRef(std::string_view a_text)
	{
		const auto bar = a_text.find('|');
		if (bar == 0 || bar == std::string_view::npos || a_text.substr(bar + 1, 2) != "0x") {
			return std::nullopt;
		}
		const auto    digits = a_text.substr(bar + 3);
		std::uint32_t id = 0;
		const auto [end, error] = std::from_chars(digits.data(), digits.data() + digits.size(), id, 16);
		if (digits.empty() || error != std::errc{} || end != digits.data() + digits.size()) {
			return std::nullopt;
		}
		return Ref{ std::string{ a_text.substr(0, bar) }, id & 0xFFFFFF };
	}

	// The pairs in one file. Every quoted "plugin|0xID" counts, two by two; a file with one left over is wrong.
	inline std::optional<std::vector<std::pair<Ref, Ref>>> ParsePairs(std::string_view a_json)
	{
		std::vector<Ref> refs;
		for (auto open = a_json.find('"'); open != std::string_view::npos; open = a_json.find('"', open + 1)) {
			const auto close = a_json.find('"', open + 1);
			if (close == std::string_view::npos) {
				return std::nullopt;
			}
			const auto text = a_json.substr(open + 1, close - open - 1);
			if (text.contains('|')) {
				auto ref = ParseRef(text);
				if (!ref) {
					return std::nullopt;
				}
				refs.push_back(std::move(*ref));
			}
			open = close;
		}
		if (refs.size() % 2) {
			return std::nullopt;
		}
		std::vector<std::pair<Ref, Ref>> pairs;
		for (std::size_t i = 0; i < refs.size(); i += 2) {
			pairs.emplace_back(refs[i], refs[i + 1]);
		}
		return pairs;
	}
}
