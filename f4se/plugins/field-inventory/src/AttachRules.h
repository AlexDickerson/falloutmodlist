#pragma once

#include "AttachPoints.h"

#include <cmath>
#include <cstddef>
#include <cstdint>
#include <span>
#include <string>
#include <string_view>
#include <vector>

// What happens to a gun's parts when one is swapped. No game code in here, so it is tested without the game.
namespace AttachRules
{
	// The parts that stand for an empty place: "[Muzzle] None", "No Bipod", "Stock - Removed". They cost nothing.
	inline bool IsNothing(std::string_view a_partName)
	{
		auto name = AttachPoints::detail::Lower(a_partName);
		if (const auto end = name.find(']'); name.starts_with('[') && end != name.npos) {
			// "[No front modules]" is all label.
			name = end + 1 < name.size() ? name.substr(end + 1) : name.substr(1, end - 1);
		}
		const auto first = name.find_first_not_of(" -");
		const auto last = name.find_last_not_of(' ');
		if (first == name.npos) {
			return false;
		}
		name = name.substr(first, last - first + 1);
		for (const std::string_view word : { "none", "nothing", "empty", "removed", "non" }) {
			if (name == word || name.ends_with(std::string{ "- " } + std::string{ word })) {
				return true;
			}
		}
		return name.starts_with("no ") || name.starts_with("without ");
	}

	struct Part
	{
		std::uint32_t              id{ 0 };
		std::uint16_t              point{ 0 };  // where it sits
		std::vector<std::uint16_t> offers;      // the points it brings along
	};

	// The parts that lose their place, because only the part that goes had it. The game takes these off without a word.
	// a_new is null if nothing takes the old part's place.
	inline std::vector<std::uint32_t> Orphans(std::span<const std::uint16_t> a_gun, std::vector<Part> a_parts, std::uint32_t a_old, const Part* a_new)
	{
		std::erase_if(a_parts, [&](const Part& a_part) { return a_part.id == a_old; });
		if (a_new) {
			a_parts.push_back(*a_new);
		}
		std::vector<std::uint32_t> out;
		for (std::size_t i = 0; i < a_parts.size();) {
			const auto point = a_parts[i].point;
			const bool held = std::ranges::find(a_gun, point) != a_gun.end() ||
			                  std::ranges::any_of(a_parts, [&](const Part& a_part) { return &a_part != &a_parts[i] && std::ranges::find(a_part.offers, point) != a_part.offers.end(); });
			if (held || point == 0xFFFF) {
				++i;
			} else {
				out.push_back(a_parts[i].id);
				a_parts.erase(a_parts.begin() + static_cast<std::ptrdiff_t>(i));
				i = 0;  // it may have held others
			}
		}
		return out;
	}

	struct Change
	{
		enum class Op
		{
			kSet,
			kMultiply,
			kAdd
		};

		Op          op;
		double      value;
		std::int8_t priority;
	};

	// The game's own arithmetic: by priority, and within one first what is set, then shares of the gun's own number,
	// then what is added. Whole numbers cut off what is behind the point.
	inline double Apply(double a_base, std::vector<Change> a_changes, bool a_whole)
	{
		std::ranges::stable_sort(a_changes, [](const Change& a_left, const Change& a_right) {
			return a_left.priority != a_right.priority ? a_left.priority < a_right.priority : a_left.op < a_right.op;
		});
		double value = a_base;
		for (const auto& change : a_changes) {
			switch (change.op) {
			case Change::Op::kSet:
				value = change.value;
				break;
			case Change::Op::kMultiply:
				value += a_whole ? std::trunc(change.value * a_base) : change.value * a_base;
				break;
			case Change::Op::kAdd:
				value += change.value;
				break;
			}
		}
		return value;
	}
}
