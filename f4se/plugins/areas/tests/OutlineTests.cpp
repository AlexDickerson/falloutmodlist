#include "Outline.h"
#include "Sections.h"

#include <cstdio>
#include <fstream>
#include <sstream>

using namespace Outline;

namespace
{
	int failures = 0;

	void Check(bool a_ok, const char* a_what)
	{
		if (!a_ok) {
			std::printf("FAILED: %s\n", a_what);
			++failures;
		}
	}

	std::optional<std::vector<Area>> From(const char* a_text)
	{
		std::istringstream file{ a_text };
		std::string        problem;
		return Read(file, problem);
	}
}

int main()
{
	// An L, so that a point can be between its arms.
	const auto areas = From("# comment\narea Test Place\r\nhide 500\noutline 0 0 100 0 100 40\noutline 40 40 40 100 0 100\nentry 1F South Road\n");
	Check(areas && areas->size() == 1, "one area");
	if (areas) {
		const auto& area = areas->front();
		Check(area.name == "Test Place" && area.hide == 500.0f && area.outline.size() == 6, "name, hide and both outline lines");
		Check(area.entries.size() == 1 && area.entries[0].form == 0x1F && area.entries[0].name == "South Road", "the entry");
		Check(area.Contains({ 20, 80 }) && area.Contains({ 80, 20 }), "inside both arms");
		Check(!area.Contains({ 80, 80 }) && !area.Contains({ -1, 20 }) && !area.Contains({ 20, 101 }), "outside");
		Check(std::abs(area.DistanceToEdge({ 20, 80 }) - 20.0f) < 0.01f, "distance from inside");
		Check(area.DistanceOutside({ 20, 80 }) == 0.0f && std::abs(area.DistanceOutside({ -30, 50 }) - 30.0f) < 0.01f, "distance from outside");
		Check(std::abs(area.DistanceOutside({ 103, -4 }) - 5.0f) < 0.01f, "distance to a corner");
	}
	const auto place = From("place High Up\ncell A0EF1 10 -20\n");
	Check(place && place->size() == 1, "one place");
	if (place) {
		const auto& up = place->front();
		Check(up.cell == 0xA0EF1 && up.at.x == 10.0f && up.at.y == -20.0f && up.entries.size() == 1 && up.entries[0].form == up.cell && up.entries[0].name == "High Up", "the place");
		Check(!up.Contains({ 10, -20 }), "a place has no inside on the map");
	}
	Check(!From("place A\n") && !From("place A\ncell 1 2\n") && !From("place A\ncell 1 2 3\ncell 1 2 3\n") && !From("place A\ncell 1 2 3\noutline 0 0 1 1 1 0\n"), "broken places are refused");
	const auto gate = From("area A\noutline 0 0 1 1 1 0\nentry 1 B\nstand 1 -2 3 90\nentry 2 C\n");
	Check(gate && gate->front().entries[0].stand && gate->front().entries[0].stand->y == -2.0f && gate->front().entries[0].stand->heading == 90.0f && !gate->front().entries[1].stand, "a spot to stand on");
	Check(!From("area A\nstand 1 2 3 4\n") && !From("area A\noutline 0 0 1 1 1 0\nentry 1 B\nstand 1 2 3\n"), "broken spots are refused");
	const auto door = From("area A\noutline 0 0 1 1 1 0\nentry 1 B\ngate 77A87 1100\n");
	Check(door && door->front().gates.size() == 1 && door->front().gates[0].form == 0x77A87 && door->front().gates[0].distance == 1100.0f, "a gate");
	Check(!From("area A\noutline 0 0 1 1 1 0\nentry 1 B\ngate 77A87\n"), "a gate without a distance is refused");
	Check(!From("hide 5\n") && !From("area A\noutline 0 0 1\nentry 1 B\n") && !From("area A\noutline 0 0 1 1\nentry 1 B\n") &&
			  !From("area A\noutline 0 0 1 1 1 0\n") && !From("area A\nnonsense\n") && !From("area A\noutline 0 0 1 1 1 0\nentry xyz B\n"),
		"broken files are refused");
	Check(std::abs(Hours({ 0, 0 }, { 70000, 0 }, 20.0f, 4.0f) - 5.0f) < 0.001f, "a kilometer is five hours");
	const auto hazy = From("area A\nhaze\noutline 0 0 0 1000 1000 1000 1000 0\nentry 1 B\n");
	Check(hazy && hazy->front().haze && !door->front().haze, "haze only where asked for");
	if (hazy) {
		const auto& square = hazy->front();
		const auto  cards = square.Cards();
		Check(cards.size() == 4 * 9, "nine cards a side");
		bool good = true;
		for (std::size_t i = 0; i < cards.size(); ++i) {
			const bool outer = i % 9 % 2;
			good = good && std::abs(square.DistanceOutside(cards[i].at) - (outer ? Card::ROWS : 0.0f)) < 0.1f &&
			       std::abs(std::hypot(cards[i].along.x, cards[i].along.y) - 1.0f) < 0.001f;
		}
		Check(good, "one row on the outline, the other outside");
	}
	const auto closed = From("area A\noutline 0 0 0 1000 1000 1000 1000 0\nentry 1 B\nexit 500 1000 100\nscenery 800 Some Plugin.esp\n");
	Check(closed && closed->front().exits.size() == 1 && closed->front().scenery.size() == 1 && closed->front().scenery[0].form == 0x800 && closed->front().scenery[0].plugin == "Some Plugin.esp", "an exit and scenery");
	Check(closed && closed->front().MayLeaveAt({ 560, 1050 }) && !closed->front().MayLeaveAt({ 1010, 500 }) && hazy && hazy->front().MayLeaveAt({ 1010, 500 }), "only through the exit, or anywhere without one");
	Check(!From("area A\noutline 0 0 1 1 1 0\nentry 1 B\nexit 1 2\n") && !From("area A\noutline 0 0 1 1 1 0\nentry 1 B\nscenery 800\n"), "broken exits and scenery are refused");
	const auto parts = From("area A\noutline 0 0 1 1 1 0\nentry 1 B\nsection 100 100 50 Yard\nsection 300 100 50 Tower\n");
	Check(parts && parts->front().SectionAt({ 110, 100 }) == 0 && parts->front().SectionAt({ 300, 140 }) == 1 && parts->front().SectionAt({ 200, 100 }) == -1, "sections");
	Check(!From("area A\noutline 0 0 1 1 1 0\nentry 1 B\nsection 100 100 50\n"), "a section without a name is refused");

	using Sections::ToRefill;
	using List = std::vector<bool>;
	Check(ToRefill({ { 0, 0, -1, false }, { 1000, 0, -1, true } }, false) == List{ true, true }, "one lives, so both are back");
	Check(ToRefill({ { 0, 0, -1, false }, { 1000, 0, -1, false } }, false) == List{ false, false }, "a cleared section stays clear");
	Check(ToRefill({ { 0, 0, -1, false }, { 9000, 0, -1, true } }, false) == List{ false, false }, "others far away don't matter");
	Check(ToRefill({ { 0, 0, -1, false }, { 9000, 0, -1, true } }, true) == List{ true, true }, "an interior is one section");
	Check(ToRefill({ { 0, 0, -1, false }, { 3000, 0, -1, false }, { 6000, 0, -1, true } }, false) == List{ true, true, true }, "a chain of neighbors is one section");
	Check(ToRefill({ { 0, 0, 0, false }, { 100, 0, 1, true } }, false) == List{ false, false } && ToRefill({ { 0, 0, 0, false }, { 9000, 0, 0, true } }, false) == List{ true, true }, "sections drawn by hand");
	Check(ToRefill({ { 0, 0, -1, true, true }, { 100, 0, -1, true } }, false) == List{ true, true } && ToRefill({ { 0, 0, -1, true }, { 100, 0, -1, true } }, false) == List{ false, false }, "hurt ones start over, untouched ones are left alone");
	std::printf(failures ? "%d failed\n" : "all passed\n", failures);
	return failures != 0;
}
