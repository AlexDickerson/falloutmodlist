#pragma once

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

// Bytes as text, for a picture inside the page.
inline std::string Base64(const std::uint8_t* a_data, std::size_t a_size)
{
	constexpr std::string_view digits{ "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/" };
	std::string                out;
	out.reserve((a_size + 2) / 3 * 4);
	for (std::size_t i = 0; i < a_size; i += 3) {
		const auto left = a_size - i;
		const auto bits = std::uint32_t{ a_data[i] } << 16 | (left > 1 ? std::uint32_t{ a_data[i + 1] } << 8 : 0u) | (left > 2 ? std::uint32_t{ a_data[i + 2] } : 0u);
		out += digits[bits >> 18];
		out += digits[bits >> 12 & 63];
		out += left > 1 ? digits[bits >> 6 & 63] : '=';
		out += left > 2 ? digits[bits & 63] : '=';
	}
	return out;
}

// Two whole numbers from the page, such as "3 17": which list it was showing, and the row.
struct RowRequest
{
	std::uint32_t list{ 0 };
	std::uint32_t row{ 0 };
};

inline bool ParseRow(std::string_view a_text, RowRequest& a_out)
{
	std::uint64_t values[2]{};
	int           index = 0;
	bool          digit = false;
	for (const char c : a_text) {
		if (c == ' ' && index == 0 && digit) {
			index = 1;
			digit = false;
		} else if (c >= '0' && c <= '9') {
			values[index] = values[index] * 10 + static_cast<std::uint64_t>(c - '0');
			digit = true;
			if (values[index] > UINT32_MAX) {
				return false;
			}
		} else {
			return false;
		}
	}
	if (index != 1 || !digit) {
		return false;
	}
	a_out = { static_cast<std::uint32_t>(values[0]), static_cast<std::uint32_t>(values[1]) };
	return true;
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

// The same with a third number, such as "3 17 5": how many of that row.
inline bool ParseRowCount(std::string_view a_text, RowRequest& a_out, std::uint32_t& a_count)
{
	const auto space = a_text.rfind(' ');
	if (space == std::string_view::npos) {
		return false;
	}
	const auto    digits = a_text.substr(space + 1);
	std::uint32_t count = 0;
	const auto [end, error] = std::from_chars(digits.data(), digits.data() + digits.size(), count);
	if (error != std::errc{} || end != digits.data() + digits.size() || count == 0 || !ParseRow(a_text.substr(0, space), a_out)) {
		return false;
	}
	a_count = count;
	return true;
}
