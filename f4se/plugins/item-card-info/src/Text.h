#pragma once

#include <format>
#include <string>

// How an ammo's flat armor pierce changes the target's armor, such as "-25". Empty if it does nothing.
// AmmoModifiers ignores a negative pierce, so that counts as nothing too.
inline std::string ArmorText(float a_pierce)
{
	return a_pierce > 0.0f ? std::format("-{:g}", a_pierce) : std::string{};
}

// The description of an attachment with its author on a line of their own.
inline std::string WithAuthor(std::string a_text, const std::string& a_author)
{
	while (!a_text.empty() && (a_text.back() == '\n' || a_text.back() == '\r' || a_text.back() == ' ')) {
		a_text.pop_back();
	}
	return a_text.empty() ? "By " + a_author : a_text + "\nBy " + a_author;
}
