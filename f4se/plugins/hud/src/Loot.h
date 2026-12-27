#pragma once

#include "Log.h"

#include <string>
#include <string_view>

// Words of the activation prompt and quick loot. Knows nothing about the game, so it is tested without it.
namespace Loot
{
	struct Item
	{
		std::string name;
		std::string count;  // empty for one
	};

	// Item sorting mods start names with a tag, "[Stimpak] Stimpak", which their own interface turns into an icon.
	inline std::string Untagged(std::string_view a_name)
	{
		const std::string plain = Log::Plain(a_name);
		if (plain.starts_with('[')) {
			const auto end = plain.find("] ");
			if (end != std::string::npos && end + 2 < plain.size()) {
				return plain.substr(end + 2);
			}
		}
		return plain;
	}

	// The game writes "Bottle Cap (37)". The number goes in a column of its own.
	inline Item Split(std::string_view a_row)
	{
		const std::string plain = Untagged(a_row);
		if (plain.ends_with(')')) {
			const auto open = plain.rfind(" (");
			if (open != std::string::npos && open > 0 && open + 3 < plain.size() &&
				plain.find_first_not_of("0123456789", open + 2) == plain.size() - 1) {
				return { plain.substr(0, open), plain.substr(open + 2, plain.size() - open - 3) };
			}
		}
		return { plain, "" };
	}

	// The game's verbs can take two lines ("UNLOCK", "[ADVANCED]") and its keys end in ")".
	inline std::string Verb(std::string_view a_text)
	{
		std::string text{ a_text };
		for (char& character : text) {
			if (character == '\r' || character == '\n') {
				character = ' ';
			}
		}
		return Log::Plain(text);
	}

	inline std::string Key(std::string_view a_text)
	{
		std::string key = Log::Plain(a_text);
		if (key.size() > 1 && key.ends_with(')')) {
			key.pop_back();
		}
		return key;
	}

	// Cuts what doesn't fit, with dots.
	inline std::string Fit(std::string_view a_text, std::size_t a_characters)
	{
		if (a_text.size() <= a_characters) {
			return std::string{ a_text };
		}
		return std::string{ a_text.substr(0, a_characters > 2 ? a_characters - 2 : 0) } + "..";
	}
}
