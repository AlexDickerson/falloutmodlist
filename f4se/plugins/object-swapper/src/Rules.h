#pragma once

// What a _SWAP.ini file says, without the game. The format is that of Base Object Swapper 2.2.0 by powerofthree
// (https://github.com/powerof3/BaseObjectSwapperF4, MIT, see THIRD-PARTY-NOTICES.md), from which this is derived.

#include <algorithm>
#include <cctype>
#include <charconv>
#include <cstdint>
#include <optional>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace Rules
{
	inline std::string_view Trim(std::string_view a_text)
	{
		const auto space = " \t\r\n";
		const auto first = a_text.find_first_not_of(space);
		return first == std::string_view::npos ? std::string_view{} : a_text.substr(first, a_text.find_last_not_of(space) - first + 1);
	}

	inline bool Same(std::string_view a_left, std::string_view a_right)
	{
		return std::ranges::equal(a_left, a_right, [](unsigned char a, unsigned char b) { return std::tolower(a) == std::tolower(b); });
	}

	// Splits at a_at, but not inside parentheses: pos(1,2,3),scale(2) has two parts. Every part is trimmed.
	inline std::vector<std::string> Split(std::string_view a_text, char a_at)
	{
		std::vector<std::string> parts;
		int                      depth = 0;
		std::size_t              start = 0;
		for (std::size_t i = 0; i <= a_text.size(); ++i) {
			if (i == a_text.size() || (a_text[i] == a_at && depth == 0)) {
				parts.emplace_back(Trim(a_text.substr(start, i - start)));
				start = i + 1;
			} else if (a_text[i] == '(') {
				++depth;
			} else if (a_text[i] == ')' && depth > 0) {
				--depth;
			}
		}
		return parts;
	}

	inline std::optional<float> Number(std::string_view a_text)
	{
		a_text = Trim(a_text);
		if (a_text.starts_with('+')) {
			a_text.remove_prefix(1);
		}
		float      value{};
		const auto [end, error] = std::from_chars(a_text.data(), a_text.data() + a_text.size(), value);
		return error == std::errc{} && end == a_text.data() + a_text.size() ? std::optional{ value } : std::nullopt;
	}

	// With or without 0x
	inline std::optional<std::uint32_t> Hex(std::string_view a_text)
	{
		a_text = Trim(a_text);
		if (a_text.starts_with("0x") || a_text.starts_with("0X")) {
			a_text.remove_prefix(2);
		}
		std::uint32_t value{};
		const auto    [end, error] = std::from_chars(a_text.data(), a_text.data() + a_text.size(), value, 16);
		return error == std::errc{} && end == a_text.data() + a_text.size() ? std::optional{ value } : std::nullopt;
	}

	// An object as the file names it: 0x1234~Mod.esp, 0x1234 or an editor ID
	struct Name
	{
		std::string                  text;
		std::string                  plugin;
		std::optional<std::uint32_t> id;  // nothing: text is an editor ID
	};

	inline std::optional<Name> ReadName(std::string_view a_text)
	{
		a_text = Trim(a_text);
		if (a_text.empty()) {
			return std::nullopt;
		}
		Name name{ std::string(a_text), {}, std::nullopt };
		if (const auto at = a_text.find('~'); at != std::string_view::npos) {
			name.id = Hex(a_text.substr(0, at));
			name.plugin = Trim(a_text.substr(at + 1));
			return name.id && !name.plugin.empty() ? std::optional{ name } : std::nullopt;
		}
		if (a_text.starts_with("0x") || a_text.starts_with("0X")) {
			name.id = Hex(a_text);
			return name.id ? std::optional{ name } : std::nullopt;
		}
		return name;
	}

	// The part of a form ID that belongs to the plugin, whatever load order is in front of it. Light plugins have 12 bits.
	constexpr std::uint32_t FullID(std::uint32_t a_id, std::uint8_t a_index, std::uint16_t a_lightIndex)
	{
		return a_index == 0xFE ? 0xFE000000u | (std::uint32_t{ a_lightIndex } & 0xFFF) << 12 | (a_id & 0xFFF) :
		                         std::uint32_t{ a_index } << 24 | (a_id & 0xFFFFFF);
	}

	enum class Dice
	{
		kReference,  // the same for a reference every time (chanceS, and without a letter)
		kLocation,   // the same for all objects of a kind in one location (chanceL)
		kRandom      // new each time the object loads (chanceR)
	};

	struct Chance
	{
		Dice  dice{ Dice::kReference };
		float percent{ 100.0f };
	};

	struct Range
	{
		float low{};
		float high{};

		// a_roll from 0 to 1
		float At(float a_roll) const { return low + (high - low) * a_roll; }
	};

	struct Point
	{
		bool  relative{ false };
		Range x, y, z;
	};

	struct Scale
	{
		bool  absolute{ false };  // then in percent, as the game stores it; otherwise it multiplies
		Range value;
	};

	struct Properties
	{
		std::optional<Point> position;
		std::optional<Point> rotation;  // in radians
		std::optional<Scale> scale;
		std::uint32_t        setFlags{ 0 };
		std::uint32_t        clearFlags{ 0 };

		bool Any() const { return position || rotation || scale || setFlags || clearFlags; }
	};

	// What stands in the parentheses of word(...)
	inline std::optional<std::string_view> Inside(std::string_view a_text)
	{
		const auto open = a_text.find('(');
		const auto close = a_text.rfind(')');
		return open != std::string_view::npos && close != std::string_view::npos && close > open ?
		           std::optional{ a_text.substr(open + 1, close - open - 1) } :
		           std::nullopt;
	}

	inline bool Nothing(std::string_view a_text)
	{
		return Trim(a_text).empty() || Same(Trim(a_text), "NONE");
	}

	inline std::optional<Range> ReadRange(std::string_view a_text)
	{
		const auto slash = a_text.find('/');
		const auto low = Number(a_text.substr(0, slash));
		const auto high = slash == std::string_view::npos ? low : Number(a_text.substr(slash + 1));
		if (!low || !high) {
			return std::nullopt;
		}
		return Range{ std::min(*low, *high), std::max(*low, *high) };
	}

	inline std::optional<Point> ReadPoint(std::string_view a_inside, bool a_relative, float a_factor)
	{
		const auto parts = Split(a_inside, ',');
		if (parts.size() != 3) {
			return std::nullopt;
		}
		Point point{ a_relative, {}, {}, {} };
		for (const auto& [part, into] : { std::pair{ &parts[0], &point.x }, std::pair{ &parts[1], &point.y }, std::pair{ &parts[2], &point.z } }) {
			const auto range = ReadRange(*part);
			if (!range) {
				return std::nullopt;
			}
			*into = { range->low * a_factor, range->high * a_factor };
		}
		return point;
	}

	// Nothing if a part isn't understood
	inline std::optional<Properties> ReadProperties(std::string_view a_text)
	{
		Properties result;
		if (Nothing(a_text)) {
			return result;
		}
		for (const auto& part : Split(a_text, ',')) {
			const auto inside = Inside(part);
			if (!inside) {
				return std::nullopt;
			}
			const auto word = Trim(std::string_view(part).substr(0, part.find('(')));
			if (word == "pos" || word == "posR" || word == "posA") {
				if (!(result.position = ReadPoint(*inside, word.ends_with('R'), 1.0f))) {
					return std::nullopt;
				}
			} else if (word == "rot" || word == "rotR" || word == "rotA") {
				if (!(result.rotation = ReadPoint(*inside, word.ends_with('R'), 3.14159265f / 180.0f))) {
					return std::nullopt;
				}
			} else if (word == "scale" || word == "scaleA" || word == "scaleR") {
				const auto range = ReadRange(*inside);
				if (!range) {
					return std::nullopt;
				}
				result.scale = Scale{ word.ends_with('A'), *range };
			} else if (word == "flags" || word == "flagsC") {
				for (const auto& flag : Split(*inside, ',')) {
					const auto bits = Hex(flag);
					if (!bits) {
						return std::nullopt;
					}
					(word.ends_with('C') ? result.clearFlags : result.setFlags) |= *bits;
				}
			} else {
				return std::nullopt;
			}
		}
		return result;
	}

	inline std::optional<Chance> ReadChance(std::string_view a_text)
	{
		if (Nothing(a_text)) {
			return Chance{};
		}
		const auto inside = Inside(a_text);
		const auto percent = inside ? Number(*inside) : std::nullopt;
		const auto word = Trim(a_text.substr(0, a_text.find('(')));
		if (!percent) {
			return std::nullopt;
		}
		if (word == "chance" || word == "chanceS") {
			return Chance{ Dice::kReference, *percent };
		}
		if (word == "chanceL") {
			return Chance{ Dice::kLocation, *percent };
		}
		return word == "chanceR" ? std::optional{ Chance{ Dice::kRandom, *percent } } : std::nullopt;
	}

	enum class Kind
	{
		kForms,       // every object of a kind
		kReferences,  // one placed object
		kProperties   // no swap, only moves, turns or resizes. [Transforms] and [Properties]
	};

	struct Section
	{
		Kind                     kind{ Kind::kForms };
		std::vector<std::string> only;  // one of these has to fit, if there are any
		std::vector<std::string> notIn;
	};

	// [Forms], or [Forms|DiamondCityLocation,-SomeCell]
	inline std::optional<Section> ReadSection(std::string_view a_text)
	{
		const auto bar = a_text.find('|');
		const auto word = Trim(a_text.substr(0, bar));
		Section    section;
		if (Same(word, "Forms")) {
			section.kind = Kind::kForms;
		} else if (Same(word, "References")) {
			section.kind = Kind::kReferences;
		} else if (Same(word, "Transforms") || Same(word, "Properties")) {
			section.kind = Kind::kProperties;
		} else {
			return std::nullopt;
		}
		if (bar != std::string_view::npos) {
			for (const auto& condition : Split(a_text.substr(bar + 1), ',')) {
				if (condition.starts_with('-')) {
					section.notIn.emplace_back(Trim(std::string_view(condition).substr(1)));
				} else if (!condition.empty()) {
					section.only.push_back(condition);
				}
			}
		}
		return section;
	}

	struct Line
	{
		Name              from;
		std::vector<Name> to;  // empty for kProperties
		Properties        properties;
		Chance            chance;
	};

	// from|to|properties|chance, or from|properties|chance for kProperties
	inline std::optional<Line> ReadLine(std::string_view a_text, Kind a_kind)
	{
		const auto  parts = Split(a_text, '|');
		std::size_t next = 0;
		const auto  take = [&]() -> std::string_view { return next < parts.size() ? std::string_view(parts[next++]) : std::string_view{}; };

		Line       line;
		const auto from = ReadName(take());
		if (!from || parts.size() < 2) {
			return std::nullopt;
		}
		line.from = *from;
		if (a_kind != Kind::kProperties) {
			for (const auto& part : Split(take(), ',')) {
				const auto to = ReadName(part);
				if (!to) {
					return std::nullopt;
				}
				line.to.push_back(*to);
			}
		}
		const auto properties = ReadProperties(take());
		const auto chance = ReadChance(take());
		if (!properties || !chance || (a_kind == Kind::kProperties && !properties->Any())) {
			return std::nullopt;
		}
		line.properties = *properties;
		line.chance = *chance;
		return line;
	}

	struct FileLine
	{
		int         number{};
		std::string text;
		bool        section{ false };  // text is what stands in the brackets
	};

	// Lines without comments. Anything after = is left out, as the original's INI reader does.
	inline std::vector<FileLine> ReadFile(std::string_view a_text)
	{
		if (a_text.starts_with("\xEF\xBB\xBF")) {
			a_text.remove_prefix(3);
		}
		std::vector<FileLine> lines;
		for (int number = 1; !a_text.empty(); ++number) {
			const auto end = a_text.find('\n');
			auto       line = Trim(a_text.substr(0, end));
			a_text = end == std::string_view::npos ? std::string_view{} : a_text.substr(end + 1);
			if (line.empty() || line.front() == ';' || line.front() == '#') {
				continue;
			}
			if (line.front() == '[') {
				if (const auto close = line.find(']'); close != std::string_view::npos) {
					lines.push_back({ number, std::string(Trim(line.substr(1, close - 1))), true });
					continue;
				}
			}
			line = Trim(line.substr(0, line.find('=')));
			if (!line.empty()) {
				lines.push_back({ number, std::string(line) });
			}
		}
		return lines;
	}

	// From 0 to below 1. The same seed and use give the same number in every game.
	constexpr float Roll(std::uint64_t a_seed, std::uint32_t a_use)
	{
		auto mixed = a_seed + (std::uint64_t{ a_use } + 1) * 0x9E3779B97F4A7C15u;  // SplitMix64
		mixed = (mixed ^ (mixed >> 30)) * 0xBF58476D1CE4E5B9u;
		mixed = (mixed ^ (mixed >> 27)) * 0x94D049BB133111EBu;
		mixed ^= mixed >> 31;
		return static_cast<float>(mixed >> 40) / static_cast<float>(1u << 24);
	}
}
