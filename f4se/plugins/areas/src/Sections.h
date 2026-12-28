#pragma once

// Which enemies belong together. A section is refilled or stays clear as a whole. No game dependency, so tests can cover it.

#include <algorithm>
#include <cmath>
#include <numeric>
#include <vector>

namespace Sections
{
	struct Spot
	{
		float x{ 0.0f };
		float y{ 0.0f };
		int   section{ -1 };  // one drawn by hand, or -1
		bool  alive{ false };
		bool  hurt{ false };  // alive, but in a fight or not at full health
	};

	// 50 meters. Without a section drawn by hand, enemies this near to each other are one section.
	inline constexpr float NEAR_BY{ 3500.0f };

	// For each enemy, whether it goes back to its start: somebody in its section lives, and somebody was killed or hurt.
	inline std::vector<bool> ToRefill(const std::vector<Spot>& a_spots, bool a_together)
	{
		std::vector<std::size_t> root(a_spots.size());
		std::iota(root.begin(), root.end(), std::size_t{ 0 });
		const auto find = [&](std::size_t a_index) {
			while (root[a_index] != a_index) {
				a_index = root[a_index];
			}
			return a_index;
		};
		for (std::size_t i = 0; i < a_spots.size(); ++i) {
			for (std::size_t j = i + 1; j < a_spots.size(); ++j) {
				const auto& a = a_spots[i];
				const auto& b = a_spots[j];
				if (a_together || (a.section == b.section && (a.section >= 0 || std::hypot(a.x - b.x, a.y - b.y) < NEAR_BY))) {
					root[find(j)] = find(i);
				}
			}
		}
		std::vector<bool> lives(a_spots.size()), touched(a_spots.size()), result(a_spots.size());
		for (std::size_t i = 0; i < a_spots.size(); ++i) {
			const auto top = find(i);
			lives[top] = lives[top] || a_spots[i].alive;
			touched[top] = touched[top] || !a_spots[i].alive || a_spots[i].hurt;
		}
		for (std::size_t i = 0; i < a_spots.size(); ++i) {
			const auto top = find(i);
			result[i] = lives[top] && touched[top];
		}
		return result;
	}
}
