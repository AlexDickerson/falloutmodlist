#include "Rule.h"

#include <algorithm>
#include <cmath>
#include <initializer_list>
#include <numeric>

namespace Rule
{
	namespace
	{
		constexpr std::uint32_t Slots(std::initializer_list<int> a_slots)
		{
			std::uint32_t mask = 0;
			for (const int slot : a_slots) {
				mask |= 1u << (slot - 30);
			}
			return mask;
		}

		constexpr auto BODY = 33;

		// 50 is the neck, 54 to 58 are unnamed slots that mods use for vests and belts
		constexpr auto TORSO = Slots({ BODY, 36, 41, 54, 55, 56, 57, 58 });
		constexpr auto HEAD = Slots({ 30, 31, 32, 46, 47, 48, 49, 50, 52 });
		constexpr auto LEFT_ARM = Slots({ BODY, 34, 37, 42 });
		constexpr auto RIGHT_ARM = Slots({ BODY, 35, 38, 43 });
		constexpr auto LEFT_LEG = Slots({ BODY, 39, 44 });
		constexpr auto RIGHT_LEG = Slots({ BODY, 40, 45 });
	}

	const char* Name(Part a_part)
	{
		switch (a_part) {
		case Part::Head:
			return "head";
		case Part::LeftArm:
			return "left arm";
		case Part::RightArm:
			return "right arm";
		case Part::LeftLeg:
			return "left leg";
		case Part::RightLeg:
			return "right leg";
		case Part::WholeBody:
			return "whole body";
		case Part::LeastCovered:
			return "least covered";
		default:
			return "torso";
		}
	}

	Part PartFromLimb(std::uint32_t a_limb)
	{
		switch (a_limb) {
		case 1:   // head 1
		case 2:   // eye
		case 5:   // head 2
		case 16:  // brain
			return Part::Head;
		case 6:
		case 7:
			return Part::LeftArm;
		case 8:
		case 9:
		case 17:  // the held weapon
			return Part::RightArm;
		case 10:
		case 11:
		case 12:
		case 23:  // foot
			return Part::LeftLeg;
		case 13:
		case 14:
		case 15:
		case 24:  // foot
			return Part::RightLeg;
		default:
			return Part::Torso;
		}
	}

	std::uint32_t SlotsCovering(Part a_part)
	{
		switch (a_part) {
		case Part::Head:
			return HEAD;
		case Part::LeftArm:
			return LEFT_ARM;
		case Part::RightArm:
			return RIGHT_ARM;
		case Part::LeftLeg:
			return LEFT_LEG;
		case Part::RightLeg:
			return RIGHT_LEG;
		default:
			return TORSO;
		}
	}

	const char* Name(Kind a_kind)
	{
		switch (a_kind) {
		case Kind::Energy:
			return "energy";
		case Kind::Fire:
			return "fire";
		case Kind::Cold:
			return "cold";
		case Kind::Electric:
			return "electric";
		default:
			return "physical";
		}
	}

	float Ratings::Against(Kind a_kind) const
	{
		const auto own = (*this)[a_kind];
		return own > 0.0f || a_kind == Kind::Physical ? own : (*this)[Kind::Energy];
	}

	Ratings WithoutArmor(const Ratings& a_totals, const Ratings& a_bases)
	{
		Ratings result;
		for (std::size_t i = 0; i < KIND_COUNT; ++i) {
			result.values[i] = std::max(0.0f, std::min(a_totals.values[i], a_bases.values[i]));
		}
		return result;
	}

	float Piece::On(Part a_part, Kind a_kind) const
	{
		if (byPart && a_kind == Kind::Physical) {
			const auto part = static_cast<std::size_t>(a_part);
			return part < physical.size() ? physical[part] : 0.0f;
		}
		return slots & SlotsCovering(a_part) ? ratings.Against(a_kind) : 0.0f;
	}

	Threshold ThresholdOf(std::span<const Piece> a_worn, const Ratings& a_resistances, Part a_part, Kind a_kind)
	{
		const auto armorOn = [&](Part a_covered) {
			float sum = 0.0f;
			for (const auto& piece : a_worn) {
				sum += piece.On(a_covered, a_kind);
			}
			return sum;
		};

		Threshold result;
		if (a_part == Part::WholeBody || a_part == Part::LeastCovered) {
			const std::array parts{ armorOn(Part::Torso), armorOn(Part::Head), armorOn(Part::LeftArm), armorOn(Part::RightArm), armorOn(Part::LeftLeg), armorOn(Part::RightLeg) };
			result.armor = a_part == Part::LeastCovered ? std::ranges::min(parts) :
				std::accumulate(parts.begin(), parts.end(), 0.0f) / static_cast<float>(parts.size());
		} else {
			result.armor = armorOn(a_part);
		}

		auto natural = a_resistances;
		for (std::size_t i = 0; i < KIND_COUNT; ++i) {
			for (const auto& piece : a_worn) {
				natural.values[i] -= piece.ratings.values[i];
			}
			natural.values[i] = std::max(0.0f, natural.values[i]);
		}
		result.natural = natural.Against(a_kind);
		return result;
	}

	float Through(float a_damage, float a_threshold, float a_minimum)
	{
		if (a_damage <= 0.0f || a_threshold <= 0.0f) {
			return 1.0f;
		}
		return std::max((a_damage - a_threshold) / a_damage, a_minimum);
	}

	Modifiers Cleaned(const Modifiers& a_modifiers)
	{
		const auto clean = [](float a_value, float a_neutral) { return std::isfinite(a_value) && a_value >= 0.0f ? a_value : a_neutral; };
		return { clean(a_modifiers.damageMult, 1.0f), clean(a_modifiers.thresholdMult, 1.0f), clean(a_modifiers.thresholdReduction, 0.0f) };
	}

	float Met(float a_threshold, const Modifiers& a_modifiers)
	{
		const auto mods = Cleaned(a_modifiers);
		return std::max(0.0f, a_threshold * mods.thresholdMult - mods.thresholdReduction);
	}

	float Through(float a_damage, float a_threshold, const Modifiers& a_modifiers, float a_minimum)
	{
		const auto mods = Cleaned(a_modifiers);
		return mods.damageMult * Through(a_damage * mods.damageMult, Met(a_threshold, mods), a_minimum);
	}

	float TotalDamage(float a_magnitude, std::int32_t a_seconds, bool a_everySecond)
	{
		return a_everySecond && a_seconds > 1 ? a_magnitude * static_cast<float>(a_seconds) : a_magnitude;
	}

	float Together(float a_damage, float a_hitsPerSecond, std::uint32_t a_pellets)
	{
		return a_damage * a_hitsPerSecond / static_cast<float>(std::max(a_pellets, 1u));
	}

	float BonusOf(std::span<const TypedDamage> a_types, float a_typed)
	{
		float plain = 0.0f;
		for (const auto& type : a_types) {
			plain += type.raw * type.gameShare;
		}
		return plain > 0.0f ? std::max(a_typed, 0.0f) / plain : 1.0f;
	}

	float TypedChange(std::span<const TypedDamage> a_types)
	{
		float change = 0.0f;
		for (const auto& type : a_types) {
			change += type.raw * (type.ruleShare - type.gameShare);
		}
		return change;
	}
}
