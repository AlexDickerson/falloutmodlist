#pragma once

#include <algorithm>
#include <string>
#include <string_view>
#include <vector>

// The messages on screen: which lines, for how long. Knows nothing about the game, so it is tested without it.
namespace Log
{
	inline constexpr std::size_t MOST_LINES{ 8 };
	inline constexpr std::size_t WIDEST{ 44 };  // characters in a row
	inline constexpr double      STAY{ 4.5 };
	inline constexpr double      FADE{ 0.5 };

	// The game's text can carry tags, and our font has ASCII only.
	inline std::string Plain(std::string_view a_text)
	{
		std::string plain;
		bool        tag = false;
		for (const char character : a_text) {
			const auto code = static_cast<unsigned char>(character);
			if (tag) {
				tag = character != '>';
			} else if (character == '<') {
				tag = true;
			} else if (code >= 0x80) {
				if (code >= 0xC0) {
					plain += '?';  // one for each character, not one for each of its bytes
				}
			} else if (code > ' ') {
				plain += character;
			} else if (!plain.empty() && plain.back() != ' ') {
				plain += ' ';
			}
		}
		if (!plain.empty() && plain.back() == ' ') {
			plain.pop_back();
		}
		return plain;
	}

	// Item sorting mods put tags into names, "[Scrap]{{{Lead, Wood}}} Battery", which their own interface turns into
	// an icon and hides.
	inline std::string Untagged(std::string_view a_text)
	{
		std::string text = Plain(a_text);
		for (auto open = text.find("{{{"); open != std::string::npos; open = text.find("{{{")) {
			const auto close = text.find("}}}", open + 3);
			if (close == std::string::npos) {
				break;
			}
			text.erase(open, close + 3 - open);
		}
		while (text.starts_with('[')) {
			const auto end = text.find(']');
			const auto name = end == std::string::npos ? end : text.find_first_not_of(' ', end + 1);
			if (name == std::string::npos) {
				break;  // the brackets are all there is
			}
			text.erase(0, name);
		}
		return Plain(text);  // no doubled or outer spaces where something was taken out
	}

	// Breaks at spaces; a word longer than a row is cut.
	inline std::vector<std::string> Rows(std::string_view a_text)
	{
		std::vector<std::string> rows;
		while (a_text.size() > WIDEST) {
			auto end = a_text.rfind(' ', WIDEST);
			if (end == std::string_view::npos || end == 0) {
				end = WIDEST;
			}
			rows.emplace_back(a_text.substr(0, end));
			a_text.remove_prefix(a_text[end] == ' ' ? end + 1 : end);
		}
		if (!a_text.empty()) {
			rows.emplace_back(a_text);
		}
		return rows;
	}

	struct Line
	{
		std::string text;
		int         count{ 1 };
		double      age{ 0.0 };

		std::string Shown() const { return count > 1 ? text + " x" + std::to_string(count) : text; }
		// In steps, so it isn't drawn again for changes that nobody can see.
		double Opacity() const { return std::clamp(static_cast<int>((STAY + FADE - age) / FADE * 16.0 + 0.999), 0, 16) / 16.0; }
	};

	// Nothing waits its turn: a message shows as soon as it comes, and the oldest makes room.
	class Lines
	{
	public:
		void Add(std::string_view a_text)
		{
			auto text = Untagged(a_text);
			if (text.empty()) {
				return;
			}
			for (auto& line : lines) {
				if (line.text == text) {
					++line.count;
					line.age = 0.0;
					return;
				}
			}
			if (lines.size() == MOST_LINES) {
				lines.erase(lines.begin());
			}
			lines.push_back({ std::move(text) });
		}

		void Pass(double a_seconds)
		{
			for (auto& line : lines) {
				line.age += a_seconds;
			}
			std::erase_if(lines, [](const Line& a_line) { return a_line.age >= STAY + FADE; });
		}

		const std::vector<Line>& All() const { return lines; }

	private:
		std::vector<Line> lines;  // oldest first
	};
}
