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

	const int width;
	const int height;

private:
	std::vector<std::uint8_t> cells;
	std::vector<float>        nearest;
};
