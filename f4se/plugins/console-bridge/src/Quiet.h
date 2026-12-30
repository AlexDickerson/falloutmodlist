#pragma once

#include <algorithm>
#include <array>
#include <cctype>
#include <chrono>
#include <string>
#include <string_view>

// How long the console has to be quiet before a command counts as finished. No game dependency.
namespace Quiet
{
	using namespace std::chrono_literals;

	constexpr auto USUAL = 250ms;
	constexpr auto SILENT = 50ms;  // a few frames, so that the game has run it before the next command arrives

	// Commands that change something and print nothing. A command that answers with text must not be listed.
	constexpr std::array<std::string_view, 11> SILENT_COMMANDS{ "additem", "disable", "enable", "modav", "removeallitems",
		"removeitem", "resethealth", "set", "setangle", "setav", "setpos" };

	// "player.setpos x 1" and "FF000A12.disable" name the command after the last dot of their first word.
	inline std::chrono::milliseconds For(std::string_view a_command)
	{
		auto word = a_command.substr(0, a_command.find(' '));
		if (const auto dot = word.rfind('.'); dot != std::string_view::npos) {
			word.remove_prefix(dot + 1);
		}
		std::string name(word);
		std::ranges::transform(name, name.begin(), [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
		return std::ranges::find(SILENT_COMMANDS, name) != SILENT_COMMANDS.end() ? SILENT : USUAL;
	}
}
