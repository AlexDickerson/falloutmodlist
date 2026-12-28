#pragma once

// The list of cells that make up each area. No game dependency, so it is tested without the game.

#include <algorithm>
#include <charconv>
#include <cstdint>
#include <cstdlib>
#include <istream>
#include <limits>
#include <optional>
#include <set>
#include <string>
#include <string_view>
#include <vector>

namespace Cells
{
	struct Cell
	{
		std::int32_t x;
		std::int32_t y;

		auto operator<=>(const Cell&) const = default;
	};

	// The cell a position is in. They are 4096 units wide.
	inline Cell At(float a_x, float a_y)
	{
		const auto index = [](float a_value) {
			const auto whole = static_cast<std::int32_t>(a_value);
			return (a_value < static_cast<float>(whole) ? whole - 1 : whole) >> 12;
		};
		return { index(a_x), index(a_y) };
	}

	struct Area
	{
		std::string    name;
		std::uint32_t  world{ 0 };
		std::set<Cell> cells;
		Cell           center{};           // always one of the cells: the game takes its physics world from the middle of its grid
		std::uint32_t  size{ 0 };          // of a square grid around the center that reaches every cell; always odd

		[[nodiscard]] bool Has(Cell a_cell) const { return cells.contains(a_cell); }
	};

	// Finds the cell with the shortest way to the farthest one, and the grid that takes.
	inline void Measure(Area& a_area)
	{
		auto best = std::numeric_limits<std::int32_t>::max();
		for (const auto& middle : a_area.cells) {
			std::int32_t reach = 0;
			for (const auto& cell : a_area.cells) {
				reach = std::max({ reach, std::abs(cell.x - middle.x), std::abs(cell.y - middle.y) });
			}
			if (reach < best) {
				best = reach;
				a_area.center = middle;
			}
		}
		a_area.size = std::max(5u, static_cast<std::uint32_t>(best) * 2 + 1);  // the game takes nothing below 5
	}

	// "area <worldspace form ID in hex> <name>", then any number of "cells x,y x,y ...". # starts a comment.
	// a_wrong gets every line that can't be read. An area without cells is left out.
	inline std::vector<Area> Read(std::istream& a_file, std::vector<std::string>& a_wrong)
	{
		std::vector<Area> areas;
		for (std::string line; std::getline(a_file, line);) {
			while (!line.empty() && (line.back() == '\r' || line.back() == ' ')) {
				line.pop_back();
			}
			std::string_view rest{ line };
			const auto       next = [&rest]() {
				rest.remove_prefix(std::min(rest.find_first_not_of(' '), rest.size()));
				const auto word = rest.substr(0, rest.find(' '));
				rest.remove_prefix(word.size());
				return word;
			};
			const auto number = [](std::string_view a_text, auto& a_out, int a_base) {
				const auto result = std::from_chars(a_text.data(), a_text.data() + a_text.size(), a_out, a_base);
				return !a_text.empty() && result.ec == std::errc{} && result.ptr == a_text.data() + a_text.size();
			};

			const auto kind = next();
			bool       good = true;
			if (kind.empty() || kind.front() == '#') {
				continue;
			} else if (kind == "area") {
				Area area;
				good = number(next(), area.world, 16);
				rest.remove_prefix(std::min(rest.find_first_not_of(' '), rest.size()));
				area.name = rest;
				good = good && !area.name.empty();
				areas.push_back(std::move(area));  // also a bad one, so that its cells don't go to the area before it
				if (!good) {
					areas.back().world = 0;
				}
			} else if (kind == "cells" && !areas.empty()) {
				for (auto word = next(); !word.empty(); word = next()) {
					const auto comma = word.find(',');
					Cell       cell{};
					if (comma != std::string_view::npos && number(word.substr(0, comma), cell.x, 10) && number(word.substr(comma + 1), cell.y, 10)) {
						areas.back().cells.insert(cell);
					} else {
						good = false;
					}
				}
			} else {
				good = false;
			}
			if (!good) {
				a_wrong.push_back(line);
			}
		}
		std::erase_if(areas, [](const Area& a_area) { return a_area.world == 0 || a_area.cells.empty(); });
		for (auto& area : areas) {
			Measure(area);
		}
		return areas;
	}

	// The area to load for someone who arrives in this cell. Where lists overlap, the one whose center is nearest.
	inline const Area* Find(const std::vector<Area>& a_areas, std::uint32_t a_world, Cell a_cell)
	{
		const Area* found{ nullptr };
		auto        nearest = std::numeric_limits<std::int32_t>::max();
		for (const auto& area : a_areas) {
			const auto away = std::max(std::abs(area.center.x - a_cell.x), std::abs(area.center.y - a_cell.y));
			if (area.world == a_world && area.Has(a_cell) && away < nearest) {
				nearest = away;
				found = &area;
			}
		}
		return found;
	}
}
