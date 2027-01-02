#pragma once

#include <string_view>

// The feature that a source file belongs to: "ammo-switch" for plugins\gunplay\ammo-switch\src\main.cpp. Empty for others.
// No game dependency, so it is tested without the game.
namespace SourceFolder
{
	constexpr std::string_view Of(std::string_view a_file)
	{
		constexpr std::string_view SLASHES{ "/\\" };
		std::string_view           feature;
		std::string_view           before;
		for (std::size_t start = 0;;) {
			const auto end = a_file.find_first_of(SLASHES, start);
			if (end == std::string_view::npos) {
				return feature;
			}
			const auto part = a_file.substr(start, end - start);
			if (part == "src") {
				feature = before;
			}
			before = part;
			start = end + 1;
		}
	}
}
