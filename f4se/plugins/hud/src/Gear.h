#pragma once

#include <algorithm>
#include <array>
#include <cctype>
#include <cstdint>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

// Which parts of the HUD the things worn on the head give. The rules are words in an item's name, read from
// FieldHUD-gear.ini, so a new item is one line there.
namespace Gear
{
	enum Feature : std::uint32_t
	{
		kPrompts = 1u << 0,
		kLoot = 1u << 1,
		kVitals = 1u << 2,
		kAmmo = 1u << 3,
		kAmmoDetail = 1u << 4,
		kMessages = 1u << 5,
		kCompass = 1u << 6,
		kEnemy = 1u << 7,
		kStealth = 1u << 8,
		kAll = (1u << 9) - 1
	};

	inline constexpr std::array<std::pair<std::string_view, Feature>, 9> NAMES{ { { "prompts", kPrompts }, { "loot", kLoot },
		{ "vitals", kVitals }, { "ammo", kAmmo }, { "ammodetail", kAmmoDetail }, { "messages", kMessages },
		{ "compass", kCompass }, { "enemy", kEnemy }, { "stealth", kStealth } } };

	struct Rules
	{
		std::vector<std::string>                           ignore;  // struck from a name first, such as "goggles up"
		std::vector<std::pair<std::string, std::uint32_t>> words;
		std::uint32_t                                      bare{ 0 };  // what there is without any gear
	};

	inline std::string Tidy(std::string_view a_text)
	{
		const auto first = a_text.find_first_not_of(" \t\r");
		if (first == std::string_view::npos) {
			return {};
		}
		std::string text{ a_text.substr(first, a_text.find_last_not_of(" \t\r") - first + 1) };
		std::ranges::transform(text, text.begin(), [](unsigned char a_char) { return static_cast<char>(std::tolower(a_char)); });
		return text;
	}

	inline std::uint32_t List(std::string_view a_list)
	{
		std::uint32_t features = 0;
		while (!a_list.empty()) {
			const auto comma = a_list.find(',');
			const auto word = Tidy(a_list.substr(0, comma));
			for (const auto& [name, feature] : NAMES) {
				if (word == name) {
					features |= feature;
				}
			}
			a_list.remove_prefix(comma == std::string_view::npos ? a_list.size() : comma + 1);
		}
		return features;
	}

	// Lines of "words in a name = features", "ignore = words" and "bare = features". ";" starts a comment.
	inline Rules Parse(std::string_view a_text)
	{
		Rules rules;
		while (!a_text.empty()) {
			const auto end = a_text.find('\n');
			auto       line = a_text.substr(0, end);
			a_text.remove_prefix(end == std::string_view::npos ? a_text.size() : end + 1);
			line = line.substr(0, line.find(';'));
			const auto equals = line.find('=');
			if (equals == std::string_view::npos) {
				continue;
			}
			const auto key = Tidy(line.substr(0, equals));
			const auto value = line.substr(equals + 1);
			if (key == "ignore") {
				if (auto words = Tidy(value); !words.empty()) {
					rules.ignore.push_back(std::move(words));
				}
			} else if (key == "bare") {
				rules.bare = List(value);
			} else if (!key.empty()) {
				rules.words.emplace_back(key, List(value));
			}
		}
		// The longer phrase goes first, so that a shorter one inside it doesn't leave half of it.
		std::ranges::sort(rules.ignore, [](const auto& a_one, const auto& a_two) { return a_one.size() > a_two.size(); });
		return rules;
	}

	inline std::uint32_t Gives(const Rules& a_rules, std::string_view a_name)
	{
		auto name = Tidy(a_name);
		for (const auto& words : a_rules.ignore) {
			for (auto at = name.find(words); at != std::string::npos; at = name.find(words)) {
				name.erase(at, words.size());
			}
		}
		std::uint32_t features = 0;
		for (const auto& [words, gives] : a_rules.words) {
			if (name.find(words) != std::string::npos) {
				features |= gives;
			}
		}
		return features;
	}
}
