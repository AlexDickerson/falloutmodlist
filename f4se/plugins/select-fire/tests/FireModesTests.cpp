#include "FireModes.h"

#include <algorithm>
#include <cstdio>

int main()
{
	using FireModes::Mode;

	int        failures = 0;
	const auto check = [&](bool a_ok, const char* a_what) {
		if (!a_ok) {
			std::printf("FAILED: %s\n", a_what);
			++failures;
		}
	};
	// The end of the lever that is farthest from the number.
	const auto tip = [](const std::vector<Shapes::Shape>& a_shapes) { return *std::ranges::min_element(a_shapes[0].contours[0]); };

	check(FireModes::Draw(Mode::kFixed).empty(), "nothing to select, nothing to see");

	const auto semi = FireModes::Draw(Mode::kSemiAuto);
	const auto full = FireModes::Draw(Mode::kFullAuto);
	check(semi.size() == 3 && full.size() == 3, "a lever and two marks");
	check(semi[1].contours.size() == 1 && semi[2].contours.size() == 3, "one bullet for semi-auto, three for full auto");
	check(semi[1].alpha == 1.0 && semi[2].alpha < 1.0, "full auto is dimmed in semi-auto");
	check(full[1].alpha < 1.0 && full[2].alpha == 1.0, "semi-auto is dimmed in full auto");
	check(tip(semi)[1] < tip(full)[1], "the lever points up for semi-auto and down for full auto");

	for (const auto& shapes : { semi, full }) {
		for (const auto& shape : shapes) {
			for (const auto& contour : shape.contours) {
				for (const auto& [x, y] : contour) {
					check(x <= FireModes::RIGHT && y >= FireModes::TOP && y <= FireModes::BOTTOM, "clear of the number and its line");
				}
			}
		}
		for (std::size_t mark = 1; mark < shapes.size(); ++mark) {
			for (const auto& contour : shapes[mark].contours) {
				check(std::ranges::max(contour)[0] < tip(shapes)[0], "the lever doesn't touch the marks");
			}
		}
	}
	return failures;
}
