#include "Settings.h"

#include <charconv>

namespace
{
	std::string_view Trim(std::string_view a_text)
	{
		constexpr std::string_view blank = " \t\r";

		const auto first = a_text.find_first_not_of(blank);
		return first == a_text.npos ? std::string_view{} : a_text.substr(first, a_text.find_last_not_of(blank) - first + 1);
	}

	bool Read(std::string_view a_text, bool& a_value)
	{
		if (a_text != "0" && a_text != "1") {
			return false;
		}
		a_value = a_text == "1";
		return true;
	}

	bool ReadShare(std::string_view a_text, float& a_value)
	{
		float      value = 0.0f;
		const auto end = a_text.data() + a_text.size();
		const auto result = std::from_chars(a_text.data(), end, value);
		if (result.ec != std::errc{} || result.ptr != end || !(value >= 0.0f && value <= 1.0f)) {
			return false;
		}
		a_value = value;
		return true;
	}
}

Settings Settings::Parse(std::string_view a_text, std::vector<std::string>& a_problems)
{
	if (a_text.starts_with("\xEF\xBB\xBF")) {
		a_text.remove_prefix(3);
	}

	Settings settings;
	while (!a_text.empty()) {
		const auto end = a_text.find('\n');
		const auto line = Trim(a_text.substr(0, end).substr(0, a_text.substr(0, end).find(';')));
		a_text.remove_prefix(end == a_text.npos ? a_text.size() : end + 1);
		if (line.empty() || line[0] == '#' || line[0] == '[') {
			continue;
		}

		const auto equals = line.find('=');
		const auto name = Trim(line.substr(0, equals));
		const auto value = equals == line.npos ? std::string_view{} : Trim(line.substr(equals + 1));

		bool ok = false;
		if (name == "bApplyRule") {
			ok = Read(value, settings.applyRule);
		} else if (name == "bLogHits") {
			ok = Read(value, settings.logHits);
		} else if (name == "fMinimumDamage") {
			ok = ReadShare(value, settings.minimumDamage);
		}
		if (!ok) {
			a_problems.emplace_back(line);
		}
	}
	return settings;
}
