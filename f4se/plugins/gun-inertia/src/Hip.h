#pragma once

#include "Motion.h"

#include <charconv>
#include <cstdint>
#include <istream>
#include <optional>
#include <span>
#include <string>
#include <string_view>
#include <unordered_map>

// Where some guns are held at the hip, compared with their animations. Aimed they are where the animation has them.
// Knows nothing about the game, so it can be tested without it. The directions are those of Motion.h.
namespace Hip
{
	inline constexpr const char* FILE_PATH{ "Data\\F4SE\\Plugins\\IronMan_HipPlaces.txt" };

	inline Motion::Offset operator+(const Motion::Offset& a_left, const Motion::Offset& a_right)
	{
		return { a_left.turnX + a_right.turnX, a_left.turnY + a_right.turnY, a_left.turnZ + a_right.turnZ,
			a_left.moveX + a_right.moveX, a_left.moveY + a_right.moveY, a_left.moveZ + a_right.moveZ, a_left.aimed };
	}

	// Lines of plugin|ID of a gun or a part|move x y z|turn x y z|a name for people.
	class Table
	{
	public:
		// a_resolve gives a form ID in this load order for a plugin and the ID within it, or 0 if it isn't loaded.
		// Returns how many lines were broken.
		template <class F>
		std::size_t Load(std::istream& a_file, F a_resolve)
		{
			places.clear();
			std::size_t broken = 0;
			for (std::string line; std::getline(a_file, line);) {
				if (!line.empty() && line.back() == '\r') {
					line.pop_back();
				}
				if (!line.empty() && line.front() != '#' && !Add(line, a_resolve)) {
					++broken;
				}
			}
			return broken;
		}

		std::size_t Size() const { return places.size(); }

		// The lines of the gun and of all its parts together.
		Motion::Offset Find(std::uint32_t a_gun, std::span<const std::uint32_t> a_parts) const
		{
			Motion::Offset place = Of(a_gun);
			for (const auto part : a_parts) {
				place = place + Of(part);
			}
			return place;
		}

	private:
		static constexpr float MOST{ 30.0f };  // a typing error shouldn't throw the gun off the screen

		Motion::Offset Of(std::uint32_t a_form) const
		{
			const auto it = places.find(a_form);
			return it != places.end() ? it->second : Motion::Offset{};
		}

		static std::string_view Cut(std::string_view& a_text, char a_at)
		{
			const auto end = a_text.find(a_at);
			const auto part = a_text.substr(0, end);
			a_text.remove_prefix(end == std::string_view::npos ? a_text.size() : end + 1);
			return part;
		}

		template <class T, class... Args>
		static std::optional<T> Number(std::string_view a_text, Args... a_format)
		{
			T          value{};
			const auto end = a_text.data() + a_text.size();
			const auto result = std::from_chars(a_text.data(), end, value, a_format...);
			return !a_text.empty() && result.ec == std::errc{} && result.ptr == end ? std::optional{ value } : std::nullopt;
		}

		static bool Three(std::string_view a_text, float& a_x, float& a_y, float& a_z)
		{
			for (float* const to : { &a_x, &a_y, &a_z }) {
				const auto value = Number<float>(Cut(a_text, ' '));
				if (!value || !(std::abs(*value) <= MOST)) {
					return false;
				}
				*to = *value;
			}
			return a_text.empty();
		}

		// False for a broken line. A line of a plugin that isn't loaded is fine and skipped.
		template <class F>
		bool Add(std::string_view a_line, F& a_resolve)
		{
			const auto     plugin = Cut(a_line, '|');
			const auto     id = Number<std::uint32_t>(Cut(a_line, '|'), 16);
			const auto     move = Cut(a_line, '|');
			const auto     turn = Cut(a_line, '|');
			Motion::Offset place;
			if (plugin.empty() || !id || !Three(move, place.moveX, place.moveY, place.moveZ) || !Three(turn, place.turnX, place.turnY, place.turnZ)) {
				return false;
			}
			if (const std::uint32_t form = a_resolve(plugin, *id)) {
				places.insert_or_assign(form, place);
			}
			return true;
		}

		std::unordered_map<std::uint32_t, Motion::Offset> places;
	};

	// Takes the gun from the hip to the eye and back.
	class Hold
	{
	public:
		// a_place at the hip, nothing of it at the eye. The result's aimed says how far between the two it is.
		Motion::Offset Update(const Motion::Offset& a_place, bool a_aiming, float a_seconds)
		{
			const float goal = a_aiming ? 1.0f : 0.0f;
			aimed += (goal - aimed) * (1.0f - std::exp(-std::max(a_seconds, 0.0f) / Motion::AIM_TIME));
			// Sights must stand truly still at the end. This is about a hundredth of a unit.
			if (std::abs(goal - aimed) < 0.003f) {
				aimed = goal;
			}
			const float left = 1.0f - aimed;
			return { a_place.turnX * left, a_place.turnY * left, a_place.turnZ * left, a_place.moveX * left, a_place.moveY * left, a_place.moveZ * left, aimed };
		}

	private:
		float aimed{ 0.0f };
	};
}
