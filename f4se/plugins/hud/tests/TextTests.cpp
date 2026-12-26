#include "Text.h"

#include <cstdio>

int main()
{
	int        failures = 0;
	const auto same = [&](std::string_view a_name, std::string_view a_is, std::string_view a_expected) {
		if (a_is != a_expected) {
			std::printf("FAILED: %.*s gave \"%.*s\"\n", static_cast<int>(a_name.size()), a_name.data(), static_cast<int>(a_is.size()), a_is.data());
			++failures;
		}
	};
	const auto check = [&](const char* a_name, bool a_ok) {
		if (!a_ok) {
			std::printf("FAILED: %s\n", a_name);
			++failures;
		}
	};

	same("padded count", Text::Count("017"), "17");
	same("empty gun", Text::Count("000"), "0");
	same("no count", Text::Count(""), "");
	same("count with a line end", Text::Count("120\r"), "120");

	same("standard ammo", Text::AmmoName("5.56 Round"), "5.56");
	same("special ammo", Text::AmmoName("5.56 AP Rounds"), "5.56 AP");
	same("sorting tag", Text::AmmoName("[Ammo] 10mm Round"), "10mm");
	same("only a tag", Text::AmmoName("[Ammo]"), "[Ammo]");
	same("no such word", Text::AmmoName("Fusion Cell"), "Fusion Cell");
	same("the word alone", Text::AmmoName("Round"), "Round");

	// Every character starts with a move, closes what it opens and stays near its cell.
	for (int code = Font::FIRST; code <= Font::LAST; ++code) {
		const char character = static_cast<char>(code);
		const auto steps = Text::Outline({ &character, 1 }, 1000.0, 0.0, 0.0);
		check("outline starts and ends", !steps.empty() && steps.front().kind == Font::M && steps.back().kind == Font::Z);
		bool open = false;
		for (const auto& step : steps) {
			check("contour order", (step.kind == Font::M) != open);
			open = step.kind != Font::Z;
			check("inside the cell", step.points[0] > -100.0 && step.points[0] < 600.0 && step.points[1] > -1000.0 && step.points[1] < 300.0);
		}
	}
	check("a space is a gap", Text::Outline(" ", 10.0, 0.0, 0.0).empty());
	check("the second letter is further right", Text::Outline(" 1", 1000.0, 0.0, 0.0).front().points[0] > Text::Advance(1000.0));
	check("words stand closer than numbers", Text::Width("48", 15.0) / 15.0 < Text::Width("48", 44.0) / 44.0);
	return failures;
}
