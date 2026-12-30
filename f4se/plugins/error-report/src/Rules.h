#pragma once

#include <algorithm>
#include <array>
#include <cstdint>
#include <format>
#include <string>
#include <string_view>
#include <vector>

namespace Rules
{
	// In the order of the dropdown in MCM's config.json. Windows virtual key codes: none, F6, F7, F8, F10.
	inline constexpr std::array<std::int32_t, 5> KEYS{ 0, 117, 118, 119, 121 };

	inline constexpr std::size_t LOG_LIMIT{ 1024 * 1024 };
	inline constexpr std::size_t NOTE_LIMIT{ 4000 };
	inline constexpr std::size_t SHOWN_LIMIT{ 200 * 1024 };  // what the page shows of one file

	inline std::int32_t KeyCode(std::int32_t a_index)
	{
		return a_index >= 0 && a_index < static_cast<std::int32_t>(KEYS.size()) ? KEYS[a_index] : 0;
	}

	// Cuts to a size at a line: a log keeps its end, where the newest lines are, and a crash log its start.
	inline std::string Cut(std::string a_text, std::size_t a_limit, bool a_keepEnd)
	{
		if (a_text.size() <= a_limit) {
			return a_text;
		}
		if (a_keepEnd) {
			const auto line = a_text.find('\n', a_text.size() - a_limit);
			return "(the start is left out)\n" + a_text.substr(line == std::string::npos ? a_text.size() - a_limit : line + 1);
		}
		const auto line = a_text.rfind('\n', a_limit);
		a_text.resize(line == std::string::npos ? a_limit : line + 1);
		return a_text + "(the rest is left out)\n";
	}

	struct Request
	{
		std::vector<std::string> left;  // names of the files the player took out
		std::string              note;
	};

	// The page sends one line of names, separated by |, then the note.
	inline Request ReadRequest(std::string_view a_text)
	{
		Request    out;
		const auto line = a_text.find('\n');
		auto       names = a_text.substr(0, line);
		while (!names.empty()) {
			const auto end = names.find('|');
			if (end != 0) {
				out.left.emplace_back(names.substr(0, end));
			}
			names.remove_prefix(end == std::string_view::npos ? names.size() : end + 1);
		}
		if (line != std::string_view::npos) {
			auto note = a_text.substr(line + 1);
			if (note.size() > NOTE_LIMIT) {
				auto size = NOTE_LIMIT;
				while (size > 0 && (static_cast<unsigned char>(note[size]) & 0xC0) == 0x80) {
					--size;  // not in the middle of a letter
				}
				note = note.substr(0, size);
			}
			out.note = note;
		}
		return out;
	}

	// A quoted JSON string. Names from mods are not always UTF-8; bytes of anything else are read as Latin-1.
	inline std::string JsonText(std::string_view a_text)
	{
		std::string out{ '"' };
		for (std::size_t i = 0; i < a_text.size();) {
			const auto byte = static_cast<std::uint8_t>(a_text[i]);
			const int  more = byte < 0x80 ? 0 : (byte >= 0xC2 && byte < 0xE0) ? 1 : (byte >= 0xE0 && byte < 0xF0) ? 2 : (byte >= 0xF0 && byte < 0xF5) ? 3 : -1;
			bool       letter = more > 0 && i + more < a_text.size();
			for (int k = 1; letter && k <= more; ++k) {
				letter = (static_cast<std::uint8_t>(a_text[i + k]) & 0xC0) == 0x80;
			}
			if (letter) {
				out += a_text.substr(i, more + 1);
				i += more + 1;
				continue;
			}
			if (byte == '"' || byte == '\\') {
				out += '\\';
				out += static_cast<char>(byte);
			} else if (byte < 0x20 || byte >= 0x80) {
				out += std::format("\\u{:04x}", byte);
			} else {
				out += static_cast<char>(byte);
			}
			++i;
		}
		return out += '"';
	}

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
}
