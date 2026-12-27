#pragma once

#include <algorithm>
#include <array>
#include <cstdint>
#include <optional>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

// The weapon slots and the rules for filling them. No game code in here, so it is tested without the game.
namespace Slots
{
	enum class Kind
	{
		kPrimary,
		kSidearm,
		kMelee,
		kThrown
	};

	inline constexpr std::array KINDS{ Kind::kPrimary, Kind::kPrimary, Kind::kSidearm, Kind::kMelee, Kind::kThrown };
	inline constexpr std::size_t COUNT{ KINDS.size() };

	// Stacks have no lasting ID, so a weapon is known by its record and its attachments. Two copies that agree
	// in both are the same to the player, too. Rebuilding a gun at a workbench makes it a new weapon.
	struct Weapon
	{
		std::uint32_t              form{ 0 };
		std::vector<std::uint32_t> parts;  // sorted

		bool operator==(const Weapon&) const = default;
	};

	enum class Answer
	{
		kInSlot,  // it has a slot, or just got a free one
		kFull,
		kCombat
	};

	class Loadout
	{
	public:
		std::array<std::optional<Weapon>, COUNT> slots;

		std::optional<std::size_t> Find(const Weapon& a_weapon) const
		{
			for (std::size_t i = 0; i < COUNT; ++i) {
				if (slots[i] == a_weapon) {
					return i;
				}
			}
			return std::nullopt;
		}

		// The game wants to equip this weapon. Outside combat a free slot takes it without asking.
		Answer Use(const Weapon& a_weapon, Kind a_kind, bool a_combat)
		{
			if (Find(a_weapon)) {
				return Answer::kInSlot;
			}
			if (a_combat) {
				return Answer::kCombat;
			}
			for (std::size_t i = 0; i < COUNT; ++i) {
				if (KINDS[i] == a_kind && !slots[i]) {
					slots[i] = a_weapon;
					return Answer::kInSlot;
				}
			}
			return Answer::kFull;
		}

		// Puts a weapon in one slot. If it was in the other primary slot, the two trade places.
		bool Put(std::size_t a_slot, const Weapon& a_weapon, Kind a_kind)
		{
			if (a_slot >= COUNT || KINDS[a_slot] != a_kind) {
				return false;
			}
			if (const auto old = Find(a_weapon)) {
				std::swap(slots[*old], slots[a_slot]);
			} else {
				slots[a_slot] = a_weapon;
			}
			return true;
		}

		// Makes room when every slot of the kind is taken: the weapon in hand gives way, or else the first slot does.
		void Replace(const Weapon& a_weapon, Kind a_kind, const std::optional<Weapon>& a_held)
		{
			if (Use(a_weapon, a_kind, false) == Answer::kInSlot) {
				return;
			}
			const auto held = a_held ? Find(*a_held) : std::nullopt;
			const auto first = static_cast<std::size_t>(std::ranges::find(KINDS, a_kind) - KINDS.begin());
			slots[held && KINDS[*held] == a_kind ? *held : first] = a_weapon;
		}
	};

	// One line of the sidearm list, "plugin.esp:0012AB  name". Anything else is a comment.
	inline std::optional<std::pair<std::string, std::uint32_t>> ParseLine(std::string_view a_line)
	{
		const auto colon = a_line.find(':');
		if (a_line.starts_with(';') || colon == std::string_view::npos || colon == 0 || a_line.size() < colon + 7) {
			return std::nullopt;
		}
		std::uint32_t id = 0;
		for (const char c : a_line.substr(colon + 1, 6)) {
			const int digit = c >= '0' && c <= '9' ? c - '0' : c >= 'A' && c <= 'F' ? c - 'A' + 10 : c >= 'a' && c <= 'f' ? c - 'a' + 10 : -1;
			if (digit < 0) {
				return std::nullopt;
			}
			id = id * 16 + static_cast<std::uint32_t>(digit);
		}
		return std::pair{ std::string{ a_line.substr(0, colon) }, id };
	}
}
