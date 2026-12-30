#pragma once

#include <charconv>
#include <string_view>

namespace SettingNumber
{
	inline bool Read(std::string_view text, float a_max, float& value)
	{
		float      number = 0.0f;
		const auto end = text.data() + text.size();
		const auto result = std::from_chars(text.data(), end, number);
		if (result.ec == std::errc{} && result.ptr == end && number >= 0.0f && number <= a_max) {
			value = number;
			return true;
		}
		return false;
	}
}
