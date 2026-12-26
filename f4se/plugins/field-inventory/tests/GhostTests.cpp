#include "Ghost.h"

#include <cstdio>

int GhostTests()
{
	using namespace Ghost;

	int        failures = 0;
	const auto check = [&](bool a_ok, const char* a_what) {
		if (!a_ok) {
			std::printf("FAILED: %s\n", a_what);
			++failures;
		}
	};

	// Two squares, 40 wide and 20 high together. The left one is in the light.
	const auto square = [](float a_left, float a_near, float a_light) {
		const Corner a{ a_left, 0, a_near, a_light }, b{ a_left + 20, 0, a_near, a_light }, c{ a_left + 20, 20, a_near, a_light }, d{ a_left, 20, a_near, a_light };
		return std::vector<Triangle>{ { a, b, c }, { a, c, d } };
	};
	auto       both = square(0, 0, 1);
	const auto dark = square(20, 0, 0);
	both.insert(both.end(), dark.begin(), dark.end());
	const auto flat = Paint(both, 100, 100);
	check(flat.width == 100 && flat.height == 50, "the picture has the shape of the model");
	const auto at = [](const Mask& a_mask, std::size_t a_column, std::size_t a_row) { return a_mask.strength[a_row * a_mask.width + a_column]; };
	check(at(flat, 25, 25) == 204 && at(flat, 75, 25) == 64, "light and shadow");
	check(at(flat, 0, 25) > 230, "the outline is bright");
	check(at(flat, 49, 25) < 255 && at(flat, 51, 25) < 255, "no line where two surfaces meet");

	auto       behind = square(0, 0, 0);
	const auto front = square(10, 5, 1);
	behind.insert(behind.begin(), front.begin(), front.end());
	const auto deep = Paint(behind, 300, 300);
	check(at(deep, 200, 100) == 204 && at(deep, 50, 100) == 64, "the nearer surface hides the other");
	check(at(deep, 100, 100) > 230, "a line where something stands in front");

	check(Paint({}, 100, 100).strength.empty(), "nothing to draw");
	check(Draw({}, View::kSide, 100, 100).strength.empty(), "no files");
	check(Draw({ { 1, 2, 3 } }, View::kSide, 100, 100).strength.empty(), "a file that isn't a model");
	check(Draw({ Parts::WriteModel({}) }, View::kFront, 100, 100).strength.empty(), "a model without anything to see");
	return failures;
}
