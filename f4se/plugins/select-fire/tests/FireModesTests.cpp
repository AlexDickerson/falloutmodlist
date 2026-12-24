#include "FireModes.h"

#include <cstdio>

int main()
{
	int        failures = 0;
	const auto check = [&](bool a_ok, const char* a_what) {
		if (!a_ok) {
			std::printf("FAILED: %s\n", a_what);
			++failures;
		}
	};
	const auto solid = [](const Shapes::Shape& a_shape) { return a_shape.size() == 1; };

	check(FireModes::Draw({}).empty(), "no gun, no icons");

	const auto semiOnly = FireModes::Draw({ .semi = true });
	check(semiOnly.size() == 1 && solid(semiOnly[0]), "a semi-auto gun has one solid cartridge");

	const auto fullOnly = FireModes::Draw({ .full = true, .fullSelected = true });
	check(fullOnly.size() == 3 && std::ranges::all_of(fullOnly, solid), "an automatic gun has three solid cartridges");

	const auto semi = FireModes::Draw({ .semi = true, .full = true });
	check(semi.size() == 4 && std::ranges::count_if(semi, solid) == 1 && solid(semi[3]), "semi-auto selected");

	const auto full = FireModes::Draw({ .semi = true, .full = true, .fullSelected = true });
	check(full.size() == 4 && std::ranges::count_if(full, solid) == 3 && !solid(full[3]), "full auto selected");
	check(full[3][0] == semi[3][0], "icons stay in place when the mode changes");
	check(full[3][0][0][0] < full[0][0][0][0], "semi-auto is on the left");

	for (const auto& shape : semi) {
		for (const auto& contour : shape) {
			for (const auto& [x, y] : contour) {
				check(x <= FireModes::RIGHT && y >= FireModes::TOP && y <= FireModes::TOP + FireModes::HEIGHT, "clear of the number");
			}
		}
	}
	return failures;
}
