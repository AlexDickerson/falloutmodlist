#include "EngineCalculations.h"

#include <cstdio>

#define CHECK(expr) do { if (!(expr)) { std::fprintf(stderr, "Failed at line %d: %s\n", __LINE__, #expr); return 1; } } while (false)

int main()
{
	using namespace EngineCalculations;
	CHECK(Faces(0, 1, 0, 0.5f) && !Faces(1, 0, 0, 0.5f));
	CHECK(Faces(0, -1, -3.14f, 0.5f));
	CHECK(HasRoom(2, 2, 32, 8, 4) && !HasRoom(2, 2, 31, 8, 4));
	CHECK(!HasRoom(3, 2, 35, 8, 4) && HasRoom(3, 2, 36, 8, 4));
	CHECK(HasRoom(1, 2, 32, 8, 4));
	float left = 3;
	CHECK(!Lower(left, 2, true, true, 3));
	CHECK(!Lower(left, 1, false, true, 3) && left == 3);
	CHECK(!Lower(left, 1, true, false, 3) && left == 3);
	CHECK(Lower(left, 3, true, true, 3));
	CHECK(ClipLength(5, 0.25f, 0.75f) == 4);

	CHECK(Weight("150").empty() && Weight("50 / \r\n").empty());
	CHECK(Weight("150 / 150 \r\n") == "150");
	std::string page = "<b>150</b> / <b>150</b>";
	CHECK(ReplaceWeight(page, "150", "250") && page == "<b>150</b> / <b>250</b>");
	CHECK(!ReplaceWeight(page, "999", "250"));

	// For a 90 degree room, a 1.5x sight gives 67.38 degrees, a 4x scope 28.07.
	const auto near = [](float a, float b) { return std::abs(a - b) < 0.001f; };
	CHECK(GunView(80, 90, 0, 2, 0) == 82);
	CHECK(GunView(80, 90, -90, 0, 1) == -10);
	CHECK(near(GunView(90, 90, -22.619865f, 0, 0), 67.380135f));
	CHECK(near(GunView(90, 90, -61.92751f, 0, 0), 90));
	CHECK(near(GunView(90, 90, -61.92751f, 0, 1), 28.07249f));
	CHECK(near(GunView(90, 90, -61.92751f, 0, 0.5f), 53.1301f));
	return 0;
}
