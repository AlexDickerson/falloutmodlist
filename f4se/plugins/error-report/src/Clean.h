#pragma once

// Takes what names the player or their PC out of text before it goes into a report. It only knows these patterns, so the
// player is shown every text before it is saved.

#include <algorithm>
#include <string>
#include <string_view>

namespace Clean
{
	struct Names
	{
		std::string profile;   // the user folder, such as C:\Users\name
		std::string user;      // the Windows account
		std::string computer;  // the PC
	};

	inline char Lower(char a_char) { return a_char >= 'A' && a_char <= 'Z' ? static_cast<char>(a_char + 32) : a_char; }

	inline bool IsWord(char a_char)
	{
		const auto lower = Lower(a_char);
		// Bytes of UTF-8 letters count as part of a word.
		return (lower >= 'a' && lower <= 'z') || (lower >= '0' && lower <= '9') || static_cast<unsigned char>(a_char) >= 0x80;
	}

	inline std::size_t Find(std::string_view a_text, std::string_view a_wanted, std::size_t a_from)
	{
		if (a_wanted.empty() || a_from >= a_text.size()) {
			return std::string_view::npos;
		}
		const auto found = std::search(a_text.begin() + a_from, a_text.end(), a_wanted.begin(), a_wanted.end(),
			[](char a_left, char a_right) { return Lower(a_left) == Lower(a_right); });
		return found == a_text.end() ? std::string_view::npos : static_cast<std::size_t>(found - a_text.begin());
	}

	inline void Replace(std::string& a_text, std::string_view a_wanted, std::string_view a_with, bool a_wholeWord)
	{
		for (std::size_t at = Find(a_text, a_wanted, 0); at != std::string_view::npos;) {
			const auto end = at + a_wanted.size();
			if (a_wholeWord && ((at > 0 && IsWord(a_text[at - 1])) || (end < a_text.size() && IsWord(a_text[end])))) {
				at = Find(a_text, a_wanted, at + 1);
				continue;
			}
			a_text.replace(at, a_wanted.size(), a_with);
			at = Find(a_text, a_wanted, at + a_with.size());
		}
	}

	// The folder below any "Users", also of a PC or account that isn't this one.
	inline void UserFolders(std::string& a_text)
	{
		constexpr std::string_view ENDS{ "\\/\"'\r\n\t|<>:*?)]," };
		for (std::size_t at = Find(a_text, "users", 0); at != std::string_view::npos; at = Find(a_text, "users", at + 5)) {
			auto start = at + 5;
			while (start < a_text.size() && (a_text[start] == '\\' || a_text[start] == '/')) {
				++start;
			}
			if (start == at + 5 || (at > 0 && a_text[at - 1] != '\\' && a_text[at - 1] != '/')) {
				continue;
			}
			auto end = a_text.find_first_of(ENDS, start);
			end = end == std::string::npos ? a_text.size() : end;
			const auto name = std::string_view{ a_text }.substr(start, end - start);
			if (!name.empty() && name != "Public" && name != "Default") {
				a_text.replace(start, end - start, "<user>");
			}
		}
	}

	inline void Emails(std::string& a_text)
	{
		const auto in = [](char a_char, std::string_view a_marks) { return IsWord(a_char) || a_marks.find(a_char) != std::string_view::npos; };
		for (auto at = a_text.find('@'); at != std::string::npos; at = a_text.find('@', at + 1)) {
			auto start = at;
			while (start > 0 && in(a_text[start - 1], "._%+-")) {
				--start;
			}
			auto end = at + 1;
			while (end < a_text.size() && in(a_text[end], ".-")) {
				++end;
			}
			while (end > at + 1 && a_text[end - 1] == '.') {
				--end;
			}
			const auto domain = std::string_view{ a_text }.substr(at + 1, end - at - 1);
			const auto dot = domain.rfind('.');
			if (start == at || dot == std::string_view::npos || dot == 0 || domain.size() - dot < 3) {
				continue;
			}
			a_text.replace(start, end - start, "<email>");
			at = start;
		}
	}

	inline std::string Scrub(std::string_view a_text, const Names& a_names)
	{
		std::string out{ a_text };
		if (a_names.profile.size() > 3) {
			auto forward = a_names.profile;
			std::ranges::replace(forward, '\\', '/');
			std::string doubled;  // as in JSON
			for (const char c : a_names.profile) {
				doubled += c;
				if (c == '\\') {
					doubled += c;
				}
			}
			for (const auto& path : { a_names.profile, forward, doubled }) {
				Replace(out, path, "<user folder>", false);
			}
		}
		UserFolders(out);
		Emails(out);
		// Names of one or two letters would take half the text with them.
		if (a_names.user.size() > 2) {
			Replace(out, a_names.user, "<user>", true);
		}
		if (a_names.computer.size() > 2) {
			Replace(out, a_names.computer, "<computer>", true);
		}
		return out;
	}
}
