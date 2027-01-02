#pragma once

// From field-inventory/src/Json.h. Not in shared/, because every plugin is compiled again when that changes.

#include <array>
#include <charconv>
#include <cstdint>
#include <format>
#include <string>
#include <string_view>

inline bool IsUtf8(std::string_view a_text)
{
	for (std::size_t i = 0; i < a_text.size();) {
		const auto byte = static_cast<std::uint8_t>(a_text[i++]);
		const int  more = byte < 0x80 ? 0 : (byte >= 0xC2 && byte < 0xE0) ? 1 : (byte >= 0xE0 && byte < 0xF0) ? 2 : (byte >= 0xF0 && byte < 0xF5) ? 3 : -1;
		if (more < 0) {
			return false;
		}
		for (int k = 0; k < more; ++k) {
			if (i == a_text.size() || (static_cast<std::uint8_t>(a_text[i++]) & 0xC0) != 0x80) {
				return false;
			}
		}
	}
	return true;
}

// A quoted JSON string. Item names from mods are not always UTF-8; those are read as Latin-1.
inline std::string JsonText(std::string_view a_text)
{
	const bool  utf8 = IsUtf8(a_text);
	std::string out{ '"' };
	for (const char c : a_text) {
		const auto byte = static_cast<std::uint8_t>(c);
		if (c == '"' || c == '\\') {
			out += '\\';
			out += c;
		} else if (byte < 0x20 || (byte >= 0x80 && !utf8)) {
			out += std::format("\\u{:04x}", byte);
		} else {
			out += c;
		}
	}
	return out += '"';
}

// A given amount of whole numbers from the page, split by single spaces, such as "93465 0 2".
template <std::size_t N>
bool ParseNumbers(std::string_view a_text, std::array<std::uint32_t, N>& a_out)
{
	const char* at = a_text.data();
	const char* end = at + a_text.size();
	for (std::size_t i = 0; i < N; ++i) {
		if (i > 0 && (at == end || *at++ != ' ')) {
			return false;
		}
		const auto result = std::from_chars(at, end, a_out[i]);
		if (result.ec != std::errc{}) {
			return false;
		}
		at = result.ptr;
	}
	return at == end;
}
