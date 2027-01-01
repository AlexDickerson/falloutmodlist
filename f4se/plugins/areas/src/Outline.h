#pragma once

// Areas and their outlines, without the game, so they can be tested.

#include <algorithm>
#include <charconv>
#include <cmath>
#include <cstdint>
#include <istream>
#include <limits>
#include <optional>
#include <string>
#include <string_view>
#include <vector>

namespace Outline
{
	struct Point
	{
		float x{ 0.0f };
		float y{ 0.0f };
	};

	// Where the player can arrive: a map marker of the game, or the cell of a place.
	struct Entry
	{
		std::uint32_t form{ 0 };
		std::string   name;

		// Where to put the player after the arrival, if the marker's own spot isn't good.
		struct Spot
		{
			float x{ 0.0f };
			float y{ 0.0f };
			float z{ 0.0f };
			float heading{ 0.0f };  // degrees, 0 is north and 90 east
		};
		std::optional<Spot> stand{};
	};

	// A gate or door that opens when the player comes near.
	struct Gate
	{
		std::uint32_t form{ 0 };
		float         distance{ 0.0f };
	};

	// Where the player may leave an area that is closed elsewhere.
	struct Exit
	{
		Point at;
		float radius{ 0.0f };
	};

	// Things in a plugin file that are there only while the player is in the area: everything that has this as its enable parent.
	struct Scenery
	{
		std::uint32_t form{ 0 };  // without the load order
		std::string   plugin;
	};

	// One card of the haze along an outline: its middle, and which way it runs.
	struct Card
	{
		static constexpr float WIDTH{ 512.0f };  // of the model. Its ends fade out, so each card overlaps half of the next
		static constexpr float ROWS{ 90.0f };    // between the two rows

		Point at;
		Point along;
	};

	// Enemies in this circle belong together, for what happens when the player flees.
	struct Section
	{
		std::string name;
		Point       at;
		float       radius{ 0.0f };
	};

	// Part of the Commonwealth with an outline, or a place: one interior that only the travel map leads to.
	struct Area
	{
		std::string        name;
		std::vector<Point> outline;
		std::vector<Entry> entries;
		std::vector<Gate>  gates;
		std::vector<Exit>  exits;    // none: the player can leave anywhere
		std::vector<Scenery> scenery;
		std::vector<Section> sections;
		float              hide{ -1.0f };  // distant buildings further than this from the outline are hidden, below 0 none
		bool               haze{ false };  // a band of haze shows the outline from nearby
		std::uint32_t      cell{ 0 };     // only a place has one
		Point              at;            // where a place is on the map

		bool Contains(Point a_at) const
		{
			bool inside = false;
			for (std::size_t i = 0, last = outline.size() - 1; i < outline.size(); last = i++) {
				const auto& a = outline[i];
				const auto& b = outline[last];
				if ((a.y > a_at.y) != (b.y > a_at.y) && a_at.x < (b.x - a.x) * (a_at.y - a.y) / (b.y - a.y) + a.x) {
					inside = !inside;
				}
			}
			return inside;
		}

		// -1 for none. In overlapping ones the first counts.
		int SectionAt(Point a_at) const
		{
			const auto it = std::ranges::find_if(sections, [&](const Section& a_section) { return std::hypot(a_at.x - a_section.at.x, a_at.y - a_section.at.y) <= a_section.radius; });
			return it != sections.end() ? static_cast<int>(it - sections.begin()) : -1;
		}

		// To the nearest edge, from either side.
		float DistanceToEdge(Point a_at) const
		{
			float best = std::numeric_limits<float>::max();
			for (std::size_t i = 0, last = outline.size() - 1; i < outline.size(); last = i++) {
				const auto& a = outline[i];
				const float dx = outline[last].x - a.x;
				const float dy = outline[last].y - a.y;
				const float length = dx * dx + dy * dy;
				const float t = length > 0.0f ? std::clamp(((a_at.x - a.x) * dx + (a_at.y - a.y) * dy) / length, 0.0f, 1.0f) : 0.0f;
				best = std::min(best, std::hypot(a.x + t * dx - a_at.x, a.y + t * dy - a_at.y));
			}
			return best;
		}

		// An area without exits can be left anywhere.
		bool MayLeaveAt(Point a_at) const
		{
			return exits.empty() || std::ranges::any_of(exits, [&](const Exit& a_exit) { return std::hypot(a_exit.at.x - a_at.x, a_exit.at.y - a_at.y) <= a_exit.radius; });
		}

		// 0 inside.
		float DistanceOutside(Point a_at) const { return Contains(a_at) ? 0.0f : DistanceToEdge(a_at); }

		// Two rows of cards, one on the outline and one outside it, half a step apart.
		std::vector<Card> Cards() const
		{
			std::vector<Card> cards;
			for (std::size_t i = 0; i < outline.size(); ++i) {
				const auto& a = outline[i];
				const auto& b = outline[(i + 1) % outline.size()];
				const float length = std::hypot(b.x - a.x, b.y - a.y);
				if (length <= 0.0f) {
					continue;
				}
				const Point along{ (b.x - a.x) / length, (b.y - a.y) / length };
				const Point middle{ (a.x + b.x) / 2.0f, (a.y + b.y) / 2.0f };
				const float out = Contains({ middle.x - along.y, middle.y + along.x }) ? -Card::ROWS : Card::ROWS;
				const auto  steps = static_cast<int>(std::ceil(length / (Card::WIDTH / 2.0f)));
				for (int half = 0; half <= steps * 2; ++half) {
					const float far = length * static_cast<float>(half) / static_cast<float>(steps * 2);
					const float side = half % 2 ? out : 0.0f;
					cards.push_back({ { a.x + along.x * far - along.y * side, a.y + along.y * far + along.x * side }, along });
				}
			}
			return cards;
		}

		Point Middle() const
		{
			Point sum;
			for (const auto& point : outline) {
				sum.x += point.x / static_cast<float>(outline.size());
				sum.y += point.y / static_cast<float>(outline.size());
			}
			return sum;
		}
	};

	// Lines of "area <name>", "hide <distance>", "haze", "outline <x> <y> <x> <y> ..." and "entry <form ID> <name>",
	// "exit <x> <y> <radius>", "scenery <form ID> <plugin>",
	// after an entry "stand <x> <y> <z> <heading>", "gate <form ID> <distance>",
	// or "place <name>" and "cell <form ID> <x> <y>".
	// Nothing if a line can't be read, with the reason in a_problem.
	inline std::optional<std::vector<Area>> Read(std::istream& a_file, std::string& a_problem)
	{
		std::vector<Area> areas;
		std::string       line;
		for (int number = 1; std::getline(a_file, line); ++number) {
			std::string_view rest{ line };
			const auto       word = [&rest]() {
				const auto start = std::min(rest.find_first_not_of(" \t\r"), rest.size());
				rest.remove_prefix(start);
				const auto result = rest.substr(0, rest.find_first_of(" \t\r"));
				rest.remove_prefix(result.size());
				return result;
			};
			const auto text = [&rest]() {
				const auto start = rest.find_first_not_of(" \t\r");
				const auto end = rest.find_last_not_of(" \t\r");
				return start == rest.npos ? std::string{} : std::string{ rest.substr(start, end - start + 1) };
			};
			const auto parse = [](std::string_view a_text, float& a_value) {
				const auto end = a_text.data() + a_text.size();
				const auto result = std::from_chars(a_text.data(), end, a_value);
				return !a_text.empty() && result.ec == std::errc{} && result.ptr == end;
			};
			const auto form = [](std::string_view a_text, std::uint32_t& a_form) {
				const auto end = a_text.data() + a_text.size();
				const auto result = std::from_chars(a_text.data(), end, a_form, 16);
				return result.ec == std::errc{} && result.ptr == end && a_form != 0;
			};
			const auto key = word();
			if (key.empty() || key.front() == '#') {
				continue;
			}
			const bool starts = key == "area" || key == "place";
			bool       good = starts || !areas.empty();
			if (!good) {
				// nothing can come before the first area
			} else if (starts) {
				areas.push_back({ .name = text() });
				good = !areas.back().name.empty();
			} else if (key == "hide") {
				good = parse(word(), areas.back().hide);
			} else if (key == "haze") {
				areas.back().haze = true;
			} else if (key == "outline") {
				while (good && !text().empty()) {
					Point point;
					good = parse(word(), point.x) && parse(word(), point.y);
					areas.back().outline.push_back(point);
				}
			} else if (key == "entry") {
				Entry entry;
				good = form(word(), entry.form);
				entry.name = text();
				good = good && !entry.name.empty();
				areas.back().entries.push_back(entry);
			} else if (key == "gate") {
				Gate gate;
				good = form(word(), gate.form) && parse(word(), gate.distance);
				areas.back().gates.push_back(gate);
			} else if (key == "exit") {
				Exit exit;
				good = parse(word(), exit.at.x) && parse(word(), exit.at.y) && parse(word(), exit.radius) && exit.radius > 0.0f;
				areas.back().exits.push_back(exit);
			} else if (key == "section") {
				Section section;
				good = parse(word(), section.at.x) && parse(word(), section.at.y) && parse(word(), section.radius) && section.radius > 0.0f;
				section.name = text();
				good = good && !section.name.empty();
				areas.back().sections.push_back(section);
			} else if (key == "scenery") {
				Scenery scenery;
				good = form(word(), scenery.form);
				scenery.plugin = text();
				good = good && !scenery.plugin.empty();
				areas.back().scenery.push_back(scenery);
			} else if (key == "stand") {
				Entry::Spot spot;
				good = !areas.back().entries.empty() && parse(word(), spot.x) && parse(word(), spot.y) && parse(word(), spot.z) && parse(word(), spot.heading);
				if (good) {
					areas.back().entries.back().stand = spot;
				}
			} else if (key == "cell") {
				auto& place = areas.back();
				good = place.entries.empty() && form(word(), place.cell) && parse(word(), place.at.x) && parse(word(), place.at.y);
				place.entries.push_back({ .form = place.cell, .name = place.name });
			} else {
				good = false;
			}
			if (!good) {
				a_problem = "line " + std::to_string(number) + " can't be read";
				return std::nullopt;
			}
		}
		for (const auto& area : areas) {
			if (area.cell ? !area.outline.empty() || area.entries.size() != 1 : area.outline.size() < 3 || area.entries.empty()) {
				a_problem = area.name + " needs an outline of three points or more and an entry, or only a cell";
				return std::nullopt;
			}
		}
		return areas;
	}

	// Game hours on foot. The map stands for a land that is a_scale times as large.
	inline float Hours(Point a_from, Point a_to, float a_scale, float a_kmPerHour)
	{
		constexpr float UNITS_PER_KM{ 70000.0f };
		return std::hypot(a_to.x - a_from.x, a_to.y - a_from.y) / UNITS_PER_KM * a_scale / a_kmPerHour;
	}
}
