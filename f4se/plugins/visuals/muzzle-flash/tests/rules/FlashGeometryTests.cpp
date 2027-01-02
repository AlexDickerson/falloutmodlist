#include "FlashGeometry.h"

#include <cstdio>

#define CHECK(expr) do { if (!(expr)) { std::fprintf(stderr, "Failed at line %d: %s\n", __LINE__, #expr); return 1; } } while (false)

int main()
{
	using namespace FlashGeometry;
	CHECK(Radius(10, 0) == 1 && Radius(10, 1) == 10);
	CHECK(Radius(10, 0.25f) == 5);
	auto straight = Rotate(0, 2);
	CHECK(straight.forward == 2 && straight.up == 0);
	auto comp = Rotate(35, 1);
	CHECK(std::abs(comp.forward - 0.819152f) < 0.00001f);
	CHECK(std::abs(comp.up - 0.573576f) < 0.00001f);
	return 0;
}
