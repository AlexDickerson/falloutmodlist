#include "Geometry.h"
#include "Store.h"

#include <cstdio>
#include <iterator>
#include <numbers>

using namespace Geometry;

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

	bool Near(float a_a, float a_b) { return std::abs(a_a - a_b) < 0.001f; }
	bool Near(const Vec& a_a, const Vec& a_b) { return (a_a - a_b).Length() < 0.01f; }

	// A camera at a_eye that looks along a_forward, 90 degrees wide and high.
	View Camera(const Vec& a_eye, const Vec& a_forward, const Vec& a_right, const Vec& a_up)
	{
		const auto row = [&](const Vec& a_way) { return std::array{ a_way.x, a_way.y, a_way.z, -a_way.Dot(a_eye) }; };
		return View{ { row(a_right), row(a_up), row(a_forward), row(a_forward) } };
	}

	void Views()
	{
		const Vec  eye{ -100000, -15000, 7000 };
		const auto view = Camera(eye, { 0, 1, 0 }, { 1, 0, 0 }, { 0, 0, 1 });
		Check(view.Forward() && Near(*view.Forward(), { 0, 1, 0 }), "looks north");
		const auto down = Camera(eye, { 0, 0, -1 }, { 1, 0, 0 }, { 0, 1, 0 }).Forward();
		Check(down && Near(*down, { 0, 0, -1 }), "looks straight down");
		Check(!View{ {} }.Forward(), "no camera, no direction");

		const auto middle = view.Project(eye + Vec{ 0, 500, 0 });
		Check(middle && Near(middle->x, 0.5f) && Near(middle->y, 0.5f), "ahead is the middle");
		const auto corner = view.Project(eye + Vec{ 500, 1000, 500 });
		Check(corner && Near(corner->x, 0.75f) && Near(corner->y, 0.25f), "right and up");
		Check(!view.Project(eye + Vec{ 0, -500, 0 }), "nothing behind");

		const auto line = view.Project(eye + Vec{ 100, 1000, 0 }, eye + Vec{ 100, -1000, 0 });
		Check(line && Near((*line)[0].x, 0.55f) && (*line)[1].x > 1.0f, "a line past the player leaves on the right");
		Check(!view.Project(eye + Vec{ 0, -10, 0 }, eye + Vec{ 0, -20, 0 }), "a line behind");
	}

	void Boxes()
	{
		constexpr auto QUARTER = std::numbers::pi_v<float> / 2;
		Box            wall{ { -100, -5, 0 }, { 100, 5, 50 }, { 1000, 1000, 0 }, {}, 1.0f };
		Check(wall.Holds({ 1090, 1000, 25 }, 1) && !wall.Holds({ 1000, 1090, 25 }, 1), "a wall from west to east");
		wall.angles.z = QUARTER;
		Check(!wall.Holds({ 1090, 1000, 25 }, 1) && wall.Holds({ 1000, 1090, 25 }, 1), "turned");
		wall.scale = 2;
		Check(wall.Holds({ 1000, 1190, 90 }, 1) && Near(wall.Volume(), 400 * 20 * 100), "and twice as large");

		// Turned a quarter clockwise, north becomes east.
		const Box pole{ { 0, 0, 0 }, { 1, 100, 1 }, {}, { 0, 0, QUARTER }, 1.0f };
		Check(pole.Holds({ 90, 0, 0 }, 2) && !pole.Holds({ -90, 0, 0 }, 2), "clockwise");
		Check(!Box{ { 0, 0, 0 }, { 1, 1, 1 }, {}, {}, 1 }.Holds({ 5, 0, 0 }, 1), "outside the margin");
	}

	Store::Json Point(float a_x) { return { { "pos", { a_x, 2.5f, -3.0f } } }; }

	void Lists()
	{
		const auto folder = std::filesystem::temp_directory_path() / "SiteMarkersTests";
		std::filesystem::remove_all(folder);
		const auto        file = folder / "deeper" / "World.json";
		const Store::Json world{ { "type", "worldspace" }, { "editor_id", "World" } };

		Store store;
		Check(store.Open(file, world) && store.Markers().empty() && !std::filesystem::exists(file), "starts empty and writes nothing");
		const auto first = store.Add(Point(1), "t1");
		Check(store.SetNote(first, "Say \"remove\" \xC3\xA9\n\\ here", "t2", true), "a note");
		Check(!store.SetNote(first, "Say \"remove\" \xC3\xA9\n\\ here", "t3", false), "the same note is no change");
		Check(store.Extend(first, Point(2), "t4") && !store.Extend(99, Point(2), "t4"), "a second point");
		const auto second = store.Add(Point(3), "t5");
		store.Save();

		Store again;
		Check(again.Open(file, world) && again.Markers() == store.Markers(), "reads what it wrote");
		Check(again.Delete(second) && !again.Delete(second) && again.Markers().size() == 1, "deletes");
		again.Save();
		Check(again.Undo() && again.Markers().size() == 2 && !again.Undo(), "undoes it");
		Check(again.Delete(second) && again.Add(Point(4), "t6") == second + 1, "a number is not used twice");
		again.Save();
		Check(again.Open(file, world) && again.Delete(second + 1), "deletes the last");
		again.Save();
		Check(again.Open(file, world) && again.Add(Point(5), "t7") == second + 2, "also not after a restart");

		Store undo;
		(void)undo.Open(folder / "Undo.json", world);
		const auto placed = undo.Add(Point(1), "t");
		(void)undo.SetNote(placed, "new", "t", true);
		(void)undo.SetNote(placed, "changed", "t", false);
		Check(undo.Undo() && (*undo.Find(placed))["note"] == "new", "undoes a change of the note");
		Check(undo.Undo() && undo.Markers().empty(), "undoes a marker with its first note");

		(void)undo.SetNote(undo.Add(Point(1), "t"), "bad \xFF byte", "t", true);
		undo.Save();
		Check(undo.Open(folder / "Undo.json", world) && undo.Markers().size() == 1, "a note that isn't UTF-8 is still written");

		std::ofstream{ file } << "{ half a fi";
		Check(!again.Open(file, world) && again.Markers().empty() && std::filesystem::exists(folder / "deeper" / "World.json.unreadable-1"), "a broken file is kept aside");
		again.Add(Point(1), "t");
		again.Save();
		std::ofstream{ file } << R"({"format":"site-markers","version":1,"next":2,"markers":[{"id":1,"note":"","points":[]}]})";
		Check(!again.Open(file, world) && std::filesystem::exists(folder / "deeper" / "World.json.unreadable-2"), "so is the next");
		std::filesystem::remove_all(folder);
	}
}

int main()
{
	Views();
	Boxes();
	Lists();
	if (failures == 0) {
		std::puts("all passed");
	}
	return failures;
}
