#pragma once

#include <SettingNumber.h>

namespace NoiseReading
{
	inline bool Read(std::string_view text, float maximum, int& value)
	{
		float number = 0.0f;
		if (!SettingNumber::Read(text, maximum, number)) {
			return false;
		}
		value = static_cast<int>(number);
		return true;
	}

	inline int Silent(float multiplier)
	{
		constexpr float SILENT{ 10.0f };
		return static_cast<int>(SILENT * multiplier);
	}
}
