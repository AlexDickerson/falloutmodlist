#pragma once

// The list of cells that make up each area. No game dependency, so it is tested without the game.

#include <algorithm>
#include <array>
#include <charconv>
#include <cstdint>
#include <cstdlib>
#include <istream>
#include <limits>
#include <map>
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

	// Cells from low up to and without high
	struct Box
	{
		Cell low{};
		Cell high{};

		[[nodiscard]] bool Empty() const { return low.x >= high.x || low.y >= high.y; }
		auto               operator<=>(const Box&) const = default;
	};

	// The distant ground comes in pieces of 4x4, 8x8, 16x16 and 32x32 cells, at multiples of their size.
	inline constexpr std::array PIECES{ 4, 8, 16, 32 };

	struct Piece
	{
		std::int32_t size;
		Cell         corner;  // lowest x and y

		auto operator<=>(const Piece&) const = default;
	};

	inline Piece PieceOf(Cell a_cell, std::int32_t a_size)
	{
		return { a_size, { a_cell.x & ~(a_size - 1), a_cell.y & ~(a_size - 1) } };
	}

	struct Area
	{
		std::string    name;
		std::uint32_t  world{ 0 };
		std::set<Cell> cells;
		Cell           center{};           // always one of the cells: the game takes its physics world from the middle of its grid
		std::uint32_t  size{ 0 };          // of a square grid around the center that reaches every cell; always odd
		std::map<Piece, Box> lowered;  // where each piece of distant ground makes way for the real one
		std::uint32_t  uneven{ 0 };    // pieces of 4x4 whose listed cells form no rectangle

		[[nodiscard]] bool Has(Cell a_cell) const { return cells.contains(a_cell); }
	};

	// The largest rectangle in a piece that has only listed cells.
	inline Box Largest(const Area& a_area, const Piece& a_piece)
	{
		Box                       best{};
		std::int32_t              most = 0;
		std::vector<std::int32_t> height(static_cast<std::size_t>(a_piece.size), 0);  // listed cells in a row, down from the current one
		for (std::int32_t y = 0; y < a_piece.size; ++y) {
			for (std::int32_t x = 0; x < a_piece.size; ++x) {
				auto& up = height[static_cast<std::size_t>(x)];
				up = a_area.Has({ a_piece.corner.x + x, a_piece.corner.y + y }) ? up + 1 : 0;
			}
			for (std::int32_t left = 0; left < a_piece.size; ++left) {
				auto lowest = a_piece.size;
				for (std::int32_t right = left; right < a_piece.size; ++right) {
					lowest = std::min(lowest, height[static_cast<std::size_t>(right)]);
					if (const auto count = lowest * (right - left + 1); count > most) {
						most = count;
						best.low = { a_piece.corner.x + left, a_piece.corner.y + y + 1 - lowest };
						best.high = { a_piece.corner.x + right + 1, a_piece.corner.y + y + 1 };
					}
				}
			}
		}
		return best;
	}

	// The game lowers the distant ground in a rectangle, so that it doesn't show through the real one. Here every piece
	// of it gets a rectangle of its own. A listed cell outside of it keeps the distant ground at full height, which may
	// show through. The other way around, a hole, would be worse.
	inline void Lower(Area& a_area)
	{
		for (const auto size : PIECES) {
			for (const auto& cell : a_area.cells) {
				a_area.lowered.try_emplace(PieceOf(cell, size));
			}
		}
		for (auto& [piece, box] : a_area.lowered) {
			box = Largest(a_area, piece);
			if (piece.size == PIECES.front()) {
				const auto listed = std::ranges::count_if(a_area.cells, [&](const Cell& a_cell) { return PieceOf(a_cell, piece.size) == piece; });
				a_area.uneven += listed != (box.high.x - box.low.x) * (box.high.y - box.low.y);
			}
			// The game leaves the rim of the rectangle up. Where the real ground carries on in the next piece, that must not be here.
			const auto all = [&](std::int32_t a_x0, std::int32_t a_x1, std::int32_t a_y0, std::int32_t a_y1) {
				for (auto x = a_x0; x < a_x1; ++x) {
					for (auto y = a_y0; y < a_y1; ++y) {
						if (!a_area.Has({ x, y })) {
							return false;
						}
					}
				}
				return true;
			};
			const auto inner = box;
			const auto end = Cell{ piece.corner.x + piece.size, piece.corner.y + piece.size };
			box.low.x -= inner.low.x == piece.corner.x && all(inner.low.x - 1, inner.low.x, inner.low.y, inner.high.y);
			box.high.x += inner.high.x == end.x && all(inner.high.x, inner.high.x + 1, inner.low.y, inner.high.y);
			box.low.y -= inner.low.y == piece.corner.y && all(inner.low.x, inner.high.x, inner.low.y - 1, inner.low.y);
			box.high.y += inner.high.y == end.y && all(inner.low.x, inner.high.x, inner.high.y, inner.high.y + 1);
		}
	}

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
			Lower(area);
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
