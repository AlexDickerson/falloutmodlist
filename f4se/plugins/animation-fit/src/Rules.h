#pragma once

#include "Fit.h"

#include <charconv>
#include <cstdint>
#include <istream>
#include <optional>
#include <sstream>
#include <string>
#include <string_view>
#include <vector>

// Reads IronMan_AnimationFit.txt. Knows nothing about the game, so it can be tested without it.
//
//   [mk18.esp|000F99]                                the gun that borrows animations
//   part WeaponMagazine 0 -0.2 1.5                   where its part is, compared to the gun the animations are from: right,
//                                                    forward, up
//   hold 1 -2 -11 2 5                                the left wrist's place on the part above while the hand holds it, in the
//                                                    part's own space. The hand goes with the part when it is closer than 2
//                                                    units to that place, and not at all beyond 5. A part can have several,
//                                                    and without one the hand never follows it.
//   pivot WeaponBolt -1.4 3.5 -0.6                   for a part that is in the same place on both guns, but whose bone isn't:
//                                                    where this gun's bone is, in the part's own space. The hand stays.
//   gun 0.1 0.5 -0.4                                 the gun's move in the right hand, for a grip in another place. The left
//                                                    hand stays where it is, so this moves the handguard in it too.
//   turn -0.2 0.1 -0.4                              the gun's turn in the right hand, in degrees around those three directions,
//                                                    for an aimed pose that points a little to the side
//   arm 0 -1 0                                       the left hand's move the rest of the time
//   skip WPNReloadReserve                            an animation of its own, left alone
namespace Rules
{
	struct Part
	{
		std::string            bone;
		Fit::Vec               move;
		Fit::Vec               pivot;
		std::vector<Fit::Hold> holds;
	};

	struct Gun
	{
		std::string              plugin;
		std::uint32_t            id{ 0 };
		std::vector<Part>        parts;
		std::vector<std::string> skip;
		Fit::Vec                 grip;
		Fit::Quat                turn;
		Fit::Vec                 arm;
	};

	inline bool SameText(std::string_view a_left, std::string_view a_right)
	{
		constexpr auto lower = [](char a_char) { return a_char >= 'A' && a_char <= 'Z' ? static_cast<char>(a_char + 32) : a_char; };
		return std::ranges::equal(a_left, a_right, {}, lower, lower);
	}

	// The file name of an animation, without folder and ending.
	inline std::string_view FileName(std::string_view a_animation)
	{
		const auto file = a_animation.substr(a_animation.find_last_of("\\/") + 1);
		return file.substr(0, file.find('.'));
	}

	inline bool Skips(const Gun& a_gun, std::string_view a_animation)
	{
		return std::ranges::any_of(a_gun.skip, [&](const auto& a_name) { return SameText(a_name, FileName(a_animation)); });
	}

	// The gun in a line such as [mk18.esp|000F99].
	inline std::optional<Gun> Header(std::string_view a_line)
	{
		const auto bar = a_line.find('|');
		const auto end = a_line.find(']');
		if (bar == std::string_view::npos || end == std::string_view::npos || end < bar || bar < 2) {
			return std::nullopt;
		}
		Gun gun;
		gun.plugin = a_line.substr(1, bar - 1);
		const auto number = a_line.substr(bar + 1, end - bar - 1);
		const auto result = std::from_chars(number.data(), number.data() + number.size(), gun.id, 16);
		return result.ec == std::errc{} && result.ptr == number.data() + number.size() ? std::optional{ std::move(gun) } : std::nullopt;
	}

	// a_wrong gets the lines that make no sense; they are left out.
	inline std::vector<Gun> Read(std::istream& a_file, std::vector<std::string>& a_wrong)
	{
		std::vector<Gun> guns;
		bool             known = false;
		for (std::string line; std::getline(a_file, line);) {
			if (const auto end = line.find_first_of(";#\r"); end != std::string::npos) {
				line.erase(end);
			}
			std::istringstream words{ line };
			std::string        word;
			if (!(words >> word)) {
				continue;
			}
			if (word.front() == '[') {
				auto gun = Header(std::string_view{ line }.substr(line.find('[')));
				known = gun.has_value();
				if (gun) {
					guns.push_back(std::move(*gun));
				} else {
					a_wrong.push_back(line);
				}
				continue;
			}
			bool ok = known;
			if (ok && (word == "part" || word == "pivot")) {
				Part  part;
				auto& place = word == "part" ? part.move : part.pivot;
				ok = static_cast<bool>(words >> part.bone >> place.x >> place.y >> place.z);
				if (ok) {
					guns.back().parts.push_back(std::move(part));
				}
			} else if (ok && word == "hold") {
				Fit::Hold hold;
				ok = !guns.back().parts.empty() && words >> hold.place.x >> hold.place.y >> hold.place.z >> hold.close >> hold.beyond &&
				     hold.close >= 0.0f && hold.beyond > hold.close;
				if (ok) {
					guns.back().parts.back().holds.push_back(hold);
				}
			} else if (ok && (word == "arm" || word == "gun" || word == "turn")) {
				Fit::Vec move;
				ok = static_cast<bool>(words >> move.x >> move.y >> move.z);
				if (ok && word == "turn") {
					guns.back().turn = Fit::Quat::Degrees(move);
				} else if (ok) {
					(word == "arm" ? guns.back().arm : guns.back().grip) = move;
				}
			} else if (ok && word == "skip") {
				ok = static_cast<bool>(words >> word);
				if (ok) {
					guns.back().skip.push_back(word);
				}
			} else {
				ok = false;
			}
			if (!ok) {
				a_wrong.push_back(line);
			}
		}
		return guns;
	}
}
