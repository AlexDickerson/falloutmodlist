#pragma once

#include <algorithm>

// What each SPECIAL point gives the player. Knows nothing about the game, so it can be tested without it.
struct Rules
{
	// Endurance sets how many action points there are, Agility how fast they come back.
	float poolBase{ 50.0f };
	float poolPerEndurance{ 10.0f };
	float refillBase{ 1.0f };  // points per second, outside combat
	float refillPerAgility{ 1.0f };

	float carryBase{ 175.0f };
	float carryPerStrength{ 10.0f };
	float carryPerEndurance{ 5.0f };

	float sprintCost{ 10.0f };             // action points per second
	float compassPerPerception{ 10.0f };  // meters

	float Pool(float a_endurance) const { return std::max(poolBase + poolPerEndurance * a_endurance, 0.0f); }
	float Refill(float a_agility) const { return std::max(refillBase + refillPerAgility * a_agility, 0.0f); }
	float Carry(float a_strength, float a_endurance) const
	{
		return std::max(carryBase + carryPerStrength * a_strength + carryPerEndurance * a_endurance, 0.0f);
	}

	// The game refills a share of the pool each second. This turns that into Refill(), and keeps what combat, perks and
	// chems do to it. a_percent is the share without any of those.
	float RefillFactor(float a_agility, float a_pool, float a_percent) const
	{
		const float normal = a_pool * a_percent / 100.0f;
		return normal > 0.0f ? Refill(a_agility) / normal : 1.0f;
	}
};
