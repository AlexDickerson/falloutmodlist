#pragma once

#include <algorithm>
#include <cctype>
#include <string>
#include <string_view>
#include <vector>

// Turns the game's "resistance" into "threshold" wherever our armor rule applies: physical, energy, fire, cold and
// electric damage. Radiation and poison don't follow the rule, so they stay a resistance.
namespace Wording
{
	enum class Kind
	{
		kNone,
		kThreshold,
		kResistance
	};

	inline bool IsLetter(char a_char)
	{
		return std::isalpha(static_cast<unsigned char>(a_char)) != 0;
	}

	inline std::string Lower(std::string_view a_text)
	{
		std::string text{ a_text };
		std::ranges::transform(text, text.begin(), [](unsigned char a_char) { return static_cast<char>(std::tolower(a_char)); });
		return text;
	}

	inline Kind KindOf(std::string_view a_word)
	{
		static constexpr std::string_view threshold[]{ "damage", "dmg", "physical", "energy", "fire", "cryo", "cold", "frost", "electrical", "electric", "electricity", "shock" };
		static constexpr std::string_view resistance[]{ "radiation", "rad", "poison" };

		const auto word = Lower(a_word);
		if (std::ranges::find(threshold, word) != std::end(threshold)) {
			return Kind::kThreshold;
		}
		return std::ranges::find(resistance, word) != std::end(resistance) ? Kind::kResistance : Kind::kNone;
	}

	// The start of the word that ends at a_end.
	inline std::size_t WordStart(std::string_view a_text, std::size_t a_end)
	{
		while (a_end > 0 && IsLetter(a_text[a_end - 1])) {
			--a_end;
		}
		return a_end;
	}

	struct Type
	{
		std::size_t      start;
		std::string_view text;
		Kind             kind;
	};

	// The damage type that ends at a_end, such as "Energy" or "electrical damage".
	inline Type TypeBefore(std::string_view a_text, std::size_t a_end)
	{
		auto start = WordStart(a_text, a_end);
		auto kind = KindOf(a_text.substr(start, a_end - start));
		if (start > 0 && a_text[start - 1] == ' ' && Lower(a_text.substr(start, a_end - start)) == "damage") {
			const auto first = WordStart(a_text, start - 1);
			if (const auto firstKind = KindOf(a_text.substr(first, start - 1 - first)); firstKind != Kind::kNone) {
				start = first;
				kind = firstKind;
			}
		}
		return { start, a_text.substr(start, a_end - start), kind };
	}

	// The length of the ", ", " and " or similar that ends at a_end, or 0.
	inline std::size_t SeparatorBefore(std::string_view a_text, std::size_t a_end)
	{
		static constexpr std::string_view separators[]{ ", and ", ", & ", " and ", " & ", ", " };
		const auto                        text = Lower(a_text.substr(0, a_end));
		for (const auto separator : separators) {
			if (text.ends_with(separator)) {
				return separator.size();
			}
		}
		return 0;
	}

	inline std::string Join(const std::vector<std::string_view>& a_parts)
	{
		std::string text;
		for (std::size_t i = 0; i < a_parts.size(); ++i) {
			if (i > 0) {
				text += i + 1 < a_parts.size() ? ", " : " and ";
			}
			text += a_parts[i];
		}
		return text;
	}

	// "threshold" written like the word it replaces.
	inline std::string Threshold(std::string_view a_word, bool a_plural)
	{
		std::string text{ a_plural ? "thresholds" : "threshold" };
		if (a_word.starts_with("RE")) {
			std::ranges::transform(text, text.begin(), [](unsigned char a_char) { return static_cast<char>(std::toupper(a_char)); });
		} else if (a_word.starts_with('R')) {
			text[0] = 'T';
		}
		return text;
	}

	inline std::string Reword(std::string_view a_text)
	{
		std::string result{ a_text };
		const auto  lower = Lower(a_text);

		// From the end, so the positions before a change stay right.
		for (auto at = lower.rfind("resist"); at != std::string::npos; at = at > 0 ? lower.rfind("resist", at - 1) : std::string::npos) {
			auto end = at;
			while (end < lower.size() && IsLetter(lower[end])) {
				++end;
			}
			// The game also has the misspelled "resistence". "Resistant" and "resists" say something else.
			const auto word = std::string_view{ lower }.substr(at, end - at);
			const bool plural = word == "resistances" || word == "resistences";
			if (!plural && word != "resist" && word != "resistance" && word != "resistence") {
				continue;
			}
			if (at == 0 || (lower[at - 1] != ' ' && lower[at - 1] != '-')) {
				continue;
			}

			std::vector<std::string_view> thresholds;
			std::vector<std::string_view> resistances;
			auto                          start = at;
			for (auto typeEnd = at - 1;;) {
				const auto type = TypeBefore(a_text, typeEnd);
				if (type.kind == Kind::kNone) {
					break;
				}
				auto& list = type.kind == Kind::kThreshold ? thresholds : resistances;
				list.insert(list.begin(), type.text);
				start = type.start;
				const auto separator = SeparatorBefore(a_text, start);
				if (separator == 0) {
					break;
				}
				typeEnd = start - separator;
			}
			if (thresholds.empty()) {
				continue;
			}

			const auto original = a_text.substr(at, end - at);
			if (resistances.empty()) {
				result.replace(at - 1, end - at + 1, " " + Threshold(original, plural));
			} else {
				result.replace(start, end - start, Join(thresholds) + " " + Threshold(original, plural) + " and " + Join(resistances) + " " + std::string{ original });
			}
			at = start;
		}

		// A few mods write "+100 DR".
		for (auto at = result.find(" DR"); at != std::string::npos; at = result.find(" DR", at + 1)) {
			const bool number = at > 0 && std::isdigit(static_cast<unsigned char>(result[at - 1])) != 0;
			const auto next = at + 3;
			if (number && (next == result.size() || std::isalnum(static_cast<unsigned char>(result[next])) == 0)) {
				result[at + 2] = 'T';
			}
		}
		return result;
	}
}
