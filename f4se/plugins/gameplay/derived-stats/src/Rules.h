#pragma once

#include <algorithm>
#include <array>
#include <cstddef>
#include <cstdint>
#include <initializer_list>
#include <span>

// One worn piece of armor. Bit n of the slots stands for biped slot 30 + n.
struct ArmorPiece
{
	std::uint32_t slots{ 0 };
	float         rating{ 0.0f };
};

// The slots that cover torso, arms and legs, the same as in damage-threshold's Rule.cpp. 33 is the whole body.
inline constexpr auto ARMOR_PARTS = [] {
	constexpr auto slots = [](std::initializer_list<int> a_slots) {
		std::uint32_t mask = 0;
		for (const int slot : a_slots) {
			mask |= 1u << (slot - 30);
		}
		return mask;
	};
	return std::array{
		slots({ 33, 36, 41, 54, 55, 56, 57, 58 }),
		slots({ 33, 34, 37, 42 }),
		slots({ 33, 35, 38, 43 }),
		slots({ 33, 39, 44 }),
		slots({ 33, 40, 45 }),
	};
}();

// How much armor someone wears: the average over torso, arms and legs. A full set counts as its own rating, a chest piece
// alone as a fifth of it. Helmets don't count.
inline float ArmorWorn(std::span<const ArmorPiece> a_pieces)
{
	float sum = 0.0f;
	for (const auto part : ARMOR_PARTS) {
		for (const auto& piece : a_pieces) {
			if (piece.slots & part) {
				sum += piece.rating;
			}
		}
	}
	return sum / static_cast<float>(ARMOR_PARTS.size());
}

// How many of torso, arms and legs a piece covers, from 0 to 5.
inline std::size_t PartsCovered(std::uint32_t a_slots)
{
	return static_cast<std::size_t>(std::ranges::count_if(ARMOR_PARTS, [&](std::uint32_t a_part) { return (a_slots & a_part) != 0; }));
}

// What each SPECIAL point gives the player. Knows nothing about the game, so it can be tested without it.
struct Rules
{
	// A new character's points for all seven stats together. Each stat takes at least 1.
	float startingPoints{ 33.0f };

	// Endurance sets how many action points there are, Agility how fast they come back.
	float poolBase{ 50.0f };
	float poolPerEndurance{ 10.0f };
	float refillBase{ 1.0f };  // points per second, outside combat
	float refillPerAgility{ 1.0f };

	// Steeper than the game's 200 + 10, so that Strength matters beyond what a gun needs.
	float carryBase{ 100.0f };
	float carryPerStrength{ 30.0f };

	float sprintCost{ 10.0f };             // action points per second
	float compassPerPerception{ 10.0f };  // meters

	// Percent faster or slower for each point above or below 5.
	float reloadPerAgility{ 5.0f };       // ballistic guns
	float reloadPerIntelligence{ 5.0f };  // energy guns

	// Endurance that armor needs, by how much of it is worn. The armor tiers are 10, 30 and 50.
	float needLight{ 2.0f };
	float needMedium{ 4.0f };
	float needHeavy{ 7.0f };
	float refillPerMissing{ 2.0f };  // points per second less for each point of Endurance that is missing

	float Pool(float a_endurance) const { return std::max(poolBase + poolPerEndurance * a_endurance, 0.0f); }
	float Refill(float a_agility) const { return std::max(refillBase + refillPerAgility * a_agility, 0.0f); }

	float Carry(float a_strength) const { return std::max(carryBase + carryPerStrength * a_strength, 0.0f); }

	float ReloadSpeed(float a_stat, float a_percent) const { return std::clamp(1.0f + (a_stat - 5.0f) * a_percent / 100.0f, 0.25f, 3.0f); }

	float Needed(float a_armor) const
	{
		return a_armor >= 40.0f ? needHeavy : a_armor >= 20.0f ? needMedium : a_armor >= 5.0f ? needLight : 0.0f;
	}
	float TooHeavy(float a_endurance, float a_needed) const { return std::max(a_needed - a_endurance, 0.0f) * refillPerMissing; }

	// The game can't take points away through the refill. It also divides by the refill to work out how long to wait after
	// the last point is spent, so the refill must stay above zero. While points are
	// drained, nothing comes back at all (measured in the game), so the drain is the whole change.
	struct Burden
	{
		float refill;
		float drain;
	};
	static Burden Under(float a_refill, float a_tooHeavy)
	{
		constexpr float LEAST = 0.5f;
		constexpr float HOLD = 0.01f;  // enough to keep the refill away
		if (a_refill <= 0.0f || a_tooHeavy <= 0.0f) {
			return { a_refill, 0.0f };
		}
		const float left = a_refill - a_tooHeavy;
		return { std::max(left, std::min(a_refill, LEAST)), left > 0.0f ? 0.0f : std::max(-left, HOLD) };
	}

	// The game refills a share of the pool each second. This turns that into Refill(), and keeps what combat, perks and
	// chems do to it. a_percent is the share without any of those.
	float RefillFactor(float a_agility, float a_pool, float a_percent) const
	{
		const float normal = a_pool * a_percent / 100.0f;
		return normal > 0.0f ? Refill(a_agility) / normal : 1.0f;
	}
};
