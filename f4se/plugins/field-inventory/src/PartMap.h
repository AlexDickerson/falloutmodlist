#pragma once

// Which part of the gun shows at each place of its picture: the triangles drawn small, each part in its own number,
// the nearest in front. No game dependency, so it is tested without the game.

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <string>
#include <vector>

class PartMap
{
public:
	// Across and down in cells, then the distance from the camera.
	using Point = std::array<float, 3>;

	static constexpr std::uint8_t NOTHING{ 0 };

	PartMap(int a_width, int a_height) :
		width(a_width), height(a_height), cells(static_cast<std::size_t>(a_width) * a_height, NOTHING), nearest(cells.size(), 1e30f)
	{}

	void Add(const Point& a_a, const Point& a_b, const Point& a_c, std::uint8_t a_part)
	{
		if (!(a_a[2] > 0 && a_b[2] > 0 && a_c[2] > 0)) {
			return;
		}
		const float area = (a_b[0] - a_a[0]) * (a_c[1] - a_a[1]) - (a_b[1] - a_a[1]) * (a_c[0] - a_a[0]);
		if (!(std::abs(area) > 1e-6f)) {
			return;
		}
		// Cells whose middle lies within.
		const auto [left, right] = std::minmax({ a_a[0], a_b[0], a_c[0] });
		const auto [top, bottom] = std::minmax({ a_a[1], a_b[1], a_c[1] });
		const int fromX = static_cast<int>(std::ceil(std::clamp(left, 0.0f, static_cast<float>(width)) - 0.5f)), toX = static_cast<int>(std::floor(std::clamp(right, 0.0f, static_cast<float>(width)) - 0.5f));
		const int fromY = static_cast<int>(std::ceil(std::clamp(top, 0.0f, static_cast<float>(height)) - 0.5f)), toY = static_cast<int>(std::floor(std::clamp(bottom, 0.0f, static_cast<float>(height)) - 0.5f));
		for (int y = (std::max)(fromY, 0); y <= toY; ++y) {
			for (int x = (std::max)(fromX, 0); x <= toX; ++x) {
				const float atX = x + 0.5f, atY = y + 0.5f;
				const float b = ((atX - a_a[0]) * (a_c[1] - a_a[1]) - (atY - a_a[1]) * (a_c[0] - a_a[0])) / area;
				const float c = ((a_b[0] - a_a[0]) * (atY - a_a[1]) - (a_b[1] - a_a[1]) * (atX - a_a[0])) / area;
				if (b < 0 || c < 0 || b + c > 1) {
					continue;
				}
				const float depth = a_a[2] + b * (a_b[2] - a_a[2]) + c * (a_c[2] - a_a[2]);
				const auto  cell = static_cast<std::size_t>(y) * width + x;
				if (depth < nearest[cell]) {
					nearest[cell] = depth;
					cells[cell] = a_part;
				}
			}
		}
	}

	std::uint8_t At(int a_x, int a_y) const { return cells[static_cast<std::size_t>(a_y) * width + a_x]; }

	// Row after row: how many cells alike, then their part.
	std::string Runs() const
	{
		std::string out;
		for (std::size_t i = 0; i < cells.size();) {
			auto end = i;
			while (end < cells.size() && cells[end] == cells[i]) {
				++end;
			}
			out += (out.empty() ? "" : ",") + std::to_string(end - i) + "," + std::to_string(cells[i]);
			i = end;
		}
		return out;
	}

	// The edges of what shows of a part, as an SVG path in cells. Steps from cell to cell come out as straight lines,
	// and specks are left out.
	std::string Outline(std::uint8_t a_part) const
	{
		// Every side between a cell of the part and another one, with the part on its right. Kept by where it starts.
		enum Way : std::uint8_t { kRight = 1, kDown = 2, kLeft = 4, kUp = 8 };
		const auto is = [&](int a_x, int a_y) { return a_x >= 0 && a_y >= 0 && a_x < width && a_y < height && At(a_x, a_y) == a_part; };
		// Only where the part is.
		int left = width, right = -1, top = height, bottom = -1;
		for (int y = 0; y < height; ++y) {
			const auto row = cells.begin() + static_cast<std::ptrdiff_t>(y) * width;
			const auto first = static_cast<int>(std::find(row, row + width, a_part) - row);
			if (first == width) {
				continue;
			}
			int last = width - 1;
			while (row[last] != a_part) {
				--last;
			}
			left = (std::min)(left, first);
			right = (std::max)(right, last);
			top = (std::min)(top, y);
			bottom = y;
		}
		if (bottom < 0) {
			return {};
		}
		const int                 across = right - left + 2;
		std::vector<std::uint8_t> sides(static_cast<std::size_t>(across) * (bottom - top + 2), 0);
		for (int y = top; y <= bottom; ++y) {
			for (int x = left; x <= right; ++x) {
				if (!is(x, y)) {
					continue;
				}
				const auto at = static_cast<std::size_t>(y - top) * across + (x - left);
				sides[at] |= is(x, y - 1) ? 0 : kRight;
				sides[at + 1] |= is(x + 1, y) ? 0 : kDown;
				sides[at + across + 1] |= is(x, y + 1) ? 0 : kLeft;
				sides[at + across] |= is(x - 1, y) ? 0 : kUp;
			}
		}
		std::string out;
		for (std::size_t start = 0; start < sides.size(); ++start) {
			while (sides[start]) {
				// Around once, through the middle of each side.
				std::vector<Spot> loop;
				float             area = 0;
				auto              at = start;
				std::uint8_t      way = 0;
				do {
					// Where two cells touch at a corner only, turn right: they stay apart.
					const std::uint8_t turn = way == kUp ? kRight : static_cast<std::uint8_t>(way << 1);
					way = way && (sides[at] & turn) ? turn : static_cast<std::uint8_t>(sides[at] & (0 - sides[at]));
					sides[at] &= static_cast<std::uint8_t>(~way);
					const float x = static_cast<float>(left + static_cast<int>(at % across)), y = static_cast<float>(top + static_cast<int>(at / across));
					const float stepX = way == kRight ? 1.0f : way == kLeft ? -1.0f : 0.0f, stepY = way == kDown ? 1.0f : way == kUp ? -1.0f : 0.0f;
					loop.push_back({ x + stepX / 2, y + stepY / 2 });
					area += x * stepY;
					at = static_cast<std::size_t>(static_cast<std::ptrdiff_t>(at) + static_cast<int>(stepX) + static_cast<int>(stepY) * across);
				} while (at != start && sides[at]);
				if (std::abs(area) < SPECK) {
					continue;
				}
				// The halves between two points far from each other, each made simpler.
				std::size_t far = 0;
				for (std::size_t i = 0; i < loop.size(); ++i) {
					if (Away(loop[i], loop[0]) > Away(loop[far], loop[0])) {
						far = i;
					}
				}
				loop.push_back(loop[0]);
				std::vector<bool> keep(loop.size(), false);
				keep[0] = keep[far] = true;
				Simplify(loop, 0, far, keep);
				Simplify(loop, far, loop.size() - 1, keep);
				char mark = 'M';
				for (std::size_t i = 0; i + 1 < loop.size(); ++i) {
					if (keep[i]) {
						out += mark + Short(loop[i][0]) + " " + Short(loop[i][1]);
						mark = 'L';
					}
				}
				out += 'Z';
			}
		}
		return out;
	}

	const int width;
	const int height;

private:
	using Spot = std::array<float, 2>;

	static constexpr float SPECK{ 12 };   // cells
	static constexpr float SLACK{ 1.05f };  // cells that a line may be off: a little more than the step from one row to the next

	static float Away(const Spot& a_a, const Spot& a_b) { return std::hypot(a_a[0] - a_b[0], a_a[1] - a_b[1]); }

	// To halves of a cell, which is all there is.
	static std::string Short(float a_number)
	{
		const int halves = static_cast<int>(std::lround(a_number * 2));
		return std::to_string(halves / 2) + (halves % 2 ? ".5" : "");
	}

	// Douglas-Peucker, without recursion
	static void Simplify(const std::vector<Spot>& a_line, std::size_t a_from, std::size_t a_to, std::vector<bool>& a_keep)
	{
		std::vector<std::array<std::size_t, 2>> open{ { a_from, a_to } };
		while (!open.empty()) {
			const auto [from, to] = open.back();
			open.pop_back();
			const auto& a = a_line[from];
			const auto& b = a_line[to];
			const float length = Away(a, b);
			float       most = SLACK;
			std::size_t which = 0;
			for (auto i = from + 1; i < to; ++i) {
				const auto& p = a_line[i];
				const float off = length > 0 ? std::abs((b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])) / length : Away(p, a);
				if (off > most) {
					most = off;
					which = i;
				}
			}
			if (which) {
				a_keep[which] = true;
				open.push_back({ from, which });
				open.push_back({ which, to });
			}
		}
	}

	std::vector<std::uint8_t> cells;
	std::vector<float>        nearest;
};
