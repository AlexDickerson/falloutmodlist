#pragma once

#include <string>
#include <string_view>
#include <vector>

struct Settings
{
	bool  applyRule{ false };      // false: only record what the rule would do
	bool  logHits{ true };
	float minimumDamage{ 0.05f };  // share of a hit that always gets through

	// Reads "name = value" lines. Problems are described in a_problems and leave the default in place.
	static Settings Parse(std::string_view a_text, std::vector<std::string>& a_problems);
};
