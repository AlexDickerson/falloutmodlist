#include "Settings.h"

#include <algorithm>
#include <charconv>
#include <cmath>
#include <iterator>
#include <optional>
#include <utility>

namespace
{
	std::string_view Trim(std::string_view a_text)
	{
		constexpr std::string_view blank = " \t\r";

		const auto first = a_text.find_first_not_of(blank);
		return first == a_text.npos ? std::string_view{} : a_text.substr(first, a_text.find_last_not_of(blank) - first + 1);
	}

	std::optional<float> Number(std::string_view a_text)
	{
		if (a_text.starts_with('+')) {
			a_text.remove_prefix(1);
		}
		float      value = 0.0f;
		const auto end = a_text.data() + a_text.size();
		const auto result = std::from_chars(a_text.data(), end, value);
		return result.ec == std::errc{} && result.ptr == end && std::isfinite(value) ? std::optional(value) : std::nullopt;
	}

	bool ReadNotNegative(std::string_view a_text, float& a_value)
	{
		const auto number = Number(a_text);
		if (!number || *number < 0.0f) {
			return false;
		}
		a_value = *number;
		return true;
	}

	// RRGGBB
	bool ReadColor(std::string_view a_text, std::uint32_t& a_value)
	{
		std::uint32_t color = 0;
		const auto    end = a_text.data() + a_text.size();
		const auto    result = std::from_chars(a_text.data(), end, color, 16);
		if (a_text.size() != 6 || result.ec != std::errc{} || result.ptr != end) {
			return false;
		}
		a_value = color;
		return true;
	}

	bool ReadSwitch(std::string_view a_text, bool& a_value)
	{
		if (a_text != "0" && a_text != "1") {
			return false;
		}
		a_value = a_text == "1";
		return true;
	}

	// plugin.esp|00ABCD
	std::optional<CriticalSettings::FormName> ReadForm(std::string_view a_text)
	{
		const auto bar = a_text.find('|');
		if (bar == a_text.npos) {
			return std::nullopt;
		}
		const auto plugin = Trim(a_text.substr(0, bar));
		const auto id = Trim(a_text.substr(bar + 1));

		std::uint32_t formID = 0;
		const auto    end = id.data() + id.size();
		const auto    result = std::from_chars(id.data(), end, formID, 16);
		if (plugin.empty() || id.empty() || result.ec != std::errc{} || result.ptr != end) {
			return std::nullopt;
		}
		return CriticalSettings::FormName{ std::string(plugin), formID };
	}

	bool ReadBonus(std::string_view a_name, std::string_view a_value, std::vector<CriticalSettings::Bonus>& a_bonuses)
	{
		const auto form = ReadForm(a_name);
		const auto chance = Number(a_value);
		if (!form || !chance) {
			return false;
		}
		a_bonuses.push_back({ form->plugin, form->formID, *chance });
		return true;
	}

	std::optional<CriticalSettings::Effect> ReadEffect(std::string_view a_text)
	{
		using enum CriticalSettings::Effect;
		constexpr std::pair<std::string_view, CriticalSettings::Effect> names[]{
			{ "none", None }, { "ap", ActionPoints }, { "stagger", Stagger }, { "limb", LimbDamage }, { "suppress", Suppress }
		};
		for (const auto& [name, effect] : names) {
			if (a_text == name) {
				return effect;
			}
		}
		return std::nullopt;
	}
}

float CriticalSettings::PerLuck(std::string_view a_type) const
{
	const auto found = perLuck.find(a_type);
	return found != perLuck.end() ? found->second : 0.0f;
}

CriticalSettings::Effect CriticalSettings::EffectOf(std::string_view a_type) const
{
	const auto found = effects.find(a_type);
	return found != effects.end() ? found->second : Effect::None;
}

CriticalSettings CriticalSettings::Parse(std::string_view a_text, std::vector<std::string>& a_problems)
{
	if (a_text.starts_with("\xEF\xBB\xBF")) {
		a_text.remove_prefix(3);
	}

	using Named = std::pair<std::string_view, float CriticalSettings::*>;
	constexpr Named numbers[]{
		{ "fActionPoints", &CriticalSettings::actionPoints },
		{ "fStagger", &CriticalSettings::stagger },
		{ "fStaggerCooldown", &CriticalSettings::staggerCooldown },
		{ "fLimbDamage", &CriticalSettings::limbDamage },
		{ "fSuppressSeconds", &CriticalSettings::suppressSeconds },
		{ "fSuppressRadius", &CriticalSettings::suppressRadius },
		{ "fSuppressNearMiss", &CriticalSettings::suppressNearMiss },
		{ "fMarkerScale", &CriticalSettings::markerScale }
	};

	CriticalSettings         settings;
	std::string_view section;
	while (!a_text.empty()) {
		const auto end = a_text.find('\n');
		const auto whole = a_text.substr(0, end);
		const auto line = Trim(whole.substr(0, whole.find(';')));
		a_text.remove_prefix(end == a_text.npos ? a_text.size() : end + 1);
		if (line.empty() || line.front() == '#') {
			continue;
		}
		if (line.front() == '[' && line.back() == ']') {
			section = line.substr(1, line.size() - 2);
			continue;
		}

		const auto equals = line.find('=');
		const auto name = Trim(line.substr(0, equals));
		const auto value = equals == line.npos ? std::string_view{} : Trim(line.substr(equals + 1));

		bool ok = false;
		if (section == "ChancePerLuck") {
			float chance = 0.0f;
			ok = !name.empty() && ReadNotNegative(value, chance);
			if (ok) {
				settings.perLuck.insert_or_assign(std::string(name), chance);
			}
		} else if (section == "ExtraChance") {
			ok = ReadBonus(name, value, settings.bonuses);
		} else if (section == "Effect") {
			const auto effect = ReadEffect(value);
			ok = !name.empty() && effect;
			if (ok) {
				settings.effects.insert_or_assign(std::string(name), *effect);
			}
		} else if (section == "StaggerImmune") {
			const auto form = ReadForm(line);
			ok = form.has_value();
			if (ok) {
				settings.staggerImmune.push_back(*form);
			}
		} else if (const auto number = std::ranges::find(numbers, name, &Named::first); number != std::end(numbers)) {
			ok = ReadNotNegative(value, settings.*number->second);
		} else if (name == "bLuckForNPCs") {
			ok = ReadSwitch(value, settings.luckForNPCs);
		} else if (name == "bLogCriticals") {
			ok = ReadSwitch(value, settings.logCriticals);
		} else if (name == "bHitMarker") {
			ok = ReadSwitch(value, settings.hitMarker);
		} else if (name == "sMarkerColor") {
			ok = ReadColor(value, settings.markerColor);
		}
		if (!ok) {
			a_problems.emplace_back(line);
		}
	}
	return settings;
}
