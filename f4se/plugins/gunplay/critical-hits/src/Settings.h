#pragma once

#include <cstdint>
#include <map>
#include <string>
#include <string_view>
#include <vector>

struct CriticalSettings
{
	// A weapon or keyword, and the percentage it adds to the chance.
	struct Bonus
	{
		std::string   plugin;
		std::uint32_t formID;  // within that plugin
		float         chance;
	};

	// What a critical hit does.
	enum class Effect
	{
		None,
		ActionPoints,
		Stagger,
		LimbDamage,
		Suppress
	};

	// A race or keyword.
	struct FormName
	{
		std::string   plugin;
		std::uint32_t formID;  // within that plugin
	};

	// 0 turns an effect off.
	float actionPoints{ 20.0f };
	float stagger{ 2.0f };  // 1 to 4
	float staggerCooldown{ 4.0f };
	float limbDamage{ 25.0f };
	float suppressSeconds{ 3.0f };
	float suppressRadius{ 5.0f };    // meters around the target
	float suppressNearMiss{ 2.0f };  // meters from the path of a shot

	// The hit marker of a critical hit, in place of the game's text.
	bool          hitMarker{ true };
	std::uint32_t markerColor{ 0xFF3030 };  // red, green, blue
	float         markerScale{ 1.6f };

	bool luckForNPCs{ false };
	bool  logCriticals{ false };

	// Percent per point of Luck. Gun families, and "other", "melee" and "explosion".
	std::map<std::string, float, std::less<>> perLuck;
	std::vector<Bonus>                        bonuses;

	std::map<std::string, Effect, std::less<>> effects;  // by the same types as perLuck
	std::vector<FormName>                      staggerImmune;

	bool AppliesTo(bool a_player) const { return a_player || luckForNPCs; }

	float  PerLuck(std::string_view a_type) const;
	Effect EffectOf(std::string_view a_type) const;

	// Reads an ini file. Lines that make no sense are listed in a_problems and skipped.
	static CriticalSettings Parse(std::string_view a_text, std::vector<std::string>& a_problems);
};
