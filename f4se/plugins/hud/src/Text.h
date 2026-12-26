#pragma once

#include "Font.h"

#include <array>
#include <cctype>
#include <string>
#include <string_view>
#include <vector>

// Words on the HUD as outlines, in pixels of its 1280 by 720 stage. Knows nothing about the game, so it is
// tested without it.
namespace Text
{
	struct Step
	{
		std::int16_t          kind{ 0 };  // Font::M, L, Q or Z
		std::array<double, 4> points{};
	};

	// The font leaves little room beside its widest characters. At these sizes "48" and "10mm" would run together.
	inline constexpr double WIDER{ 0.03 };

	inline double Advance(double a_size) { return a_size * (Font::ADVANCE / Font::UNITS + WIDER); }
	inline double Width(std::string_view a_text, double a_size) { return Advance(a_size) * static_cast<double>(a_text.size()); }

	// a_x is the left end and a_y the line the letters stand on. The font covers ASCII; anything else becomes a gap.
	inline std::vector<Step> Outline(std::string_view a_text, double a_size, double a_x, double a_y)
	{
		std::vector<Step> steps;
		const double      scale = a_size / Font::UNITS;
		for (const char character : a_text) {
			const int code = static_cast<unsigned char>(character);
			if (code >= Font::FIRST && code <= Font::LAST) {
				const auto index = static_cast<std::size_t>(code - Font::FIRST);
				for (std::size_t i = Font::STARTS[index]; i < Font::STARTS[index + 1];) {
					Step              step{ Font::OUTLINES[i++] };
					const std::size_t numbers = step.kind == Font::Z ? 0 : step.kind == Font::Q ? 4 : 2;
					for (std::size_t n = 0; n < numbers; ++n) {
						step.points[n] = (n % 2 == 0 ? a_x : a_y) + Font::OUTLINES[i++] * scale;
					}
					steps.push_back(step);
				}
			}
			a_x += Advance(a_size);
		}
		return steps;
	}

	// The game pads the rounds in the gun with zeros.
	inline std::string Count(std::string_view a_text)
	{
		std::string digits;
		for (const char character : a_text) {
			if (character >= '0' && character <= '9') {
				digits += character;
			}
		}
		const auto first = digits.find_first_not_of('0');
		return digits.empty() ? digits : first == std::string::npos ? "0" : digits.substr(first);
	}

	// "[Ammo] 5.56 AP Rounds" becomes "5.56 AP": the counter has little room, and there it can only be ammo.
	inline std::string AmmoName(std::string_view a_name)
	{
		const auto trim = [&] {
			while (!a_name.empty() && a_name.front() == ' ') {
				a_name.remove_prefix(1);
			}
			while (!a_name.empty() && a_name.back() == ' ') {
				a_name.remove_suffix(1);
			}
		};
		trim();
		if (a_name.starts_with('[')) {
			if (const auto end = a_name.find(']'); end != std::string_view::npos && end + 1 < a_name.size()) {
				a_name.remove_prefix(end + 1);
				trim();
			}
		}
		for (const std::string_view word : { " rounds", " round" }) {
			if (a_name.size() <= word.size()) {
				continue;
			}
			const auto tail = a_name.substr(a_name.size() - word.size());
			bool       same = true;
			for (std::size_t i = 0; i < word.size(); ++i) {
				same = same && std::tolower(static_cast<unsigned char>(tail[i])) == word[i];
			}
			if (same) {
				a_name.remove_suffix(word.size());
				break;
			}
		}
		constexpr std::size_t MOST{ 22 };
		return std::string{ a_name.substr(0, MOST) };
	}
}
