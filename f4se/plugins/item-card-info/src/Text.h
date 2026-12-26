#pragma once

#include <cctype>
#include <format>
#include <string>
#include <string_view>

// How an ammo's flat armor pierce changes the target's armor, such as "-25". Empty if it does nothing.
// AmmoModifiers ignores a negative pierce, so that counts as nothing too.
inline std::string ArmorText(float a_pierce)
{
	return a_pierce > 0.0f ? std::format("-{:g}", a_pierce) : std::string{};
}

// Whether a name says that a slot stays empty: "None", "[Rail] None", "No Muzzle". Many mods mark such a choice only this way.
inline bool MeansNothing(std::string_view a_name)
{
	while (!a_name.empty() && (a_name.front() == ' ' || a_name.front() == '[')) {
		const auto tag = a_name.front() == '[' ? a_name.find(']') : 0;
		if (tag == std::string_view::npos) {
			return false;
		}
		a_name.remove_prefix(tag + 1);
	}
	const auto letters = [&a_name](std::size_t a_index) {
		return a_index < a_name.size() ? std::tolower(static_cast<unsigned char>(a_name[a_index])) : 0;
	};
	if (letters(0) != 'n' || letters(1) != 'o') {
		return false;
	}
	if (letters(2) == 'n' && letters(3) == 'e') {
		return !std::isalnum(letters(4));
	}
	return letters(2) == ' ' && std::isalpha(letters(3));  // not "No 4 Scope"
}

// The description of an attachment with its author on a line of their own.
inline std::string WithAuthor(std::string a_text, const std::string& a_author)
{
	while (!a_text.empty() && (a_text.back() == '\n' || a_text.back() == '\r' || a_text.back() == ' ')) {
		a_text.pop_back();
	}
	return a_text.empty() ? "By " + a_author : a_text + "\nBy " + a_author;
}
