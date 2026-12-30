#include "SuitLayout.h"

#include <cstdio>

#define CHECK(expr) do { if (!(expr)) { std::fprintf(stderr, "Failed at line %d: %s\n", __LINE__, #expr); return 1; } } while (false)

int main()
{
	using namespace SuitParts;
	Protection ratings{};
	CHECK(ApplyProtection(0, ratings) && ratings[0] == 0);
	CHECK(ApplyProtection(3, ratings) && ratings[0] == 50);
	CHECK(ApplyProtection(45, ratings) && ratings[5] == 40);
	CHECK(!ApplyProtection(46, ratings) && !ApplyProtection(48, ratings));
	CHECK(!ApplyProtection(0xFFFFFFFFu, ratings));
	CHECK(ratings[0] == 50 && ratings[5] == 40 && ratings[1] == 0);

	constexpr unsigned first = 0x1800;
	CHECK(PartIndex(first - 1, first) == 0 && PartIndex(first, first) == 1);
	CHECK(ZoneOf(PartIndex(first + 31, first)) == 0);
	CHECK(ZoneOf(PartIndex(first + 32, first)) == 1);
	CHECK(PartIndex(first + 255, first) == 256 && ZoneOf(256) == 7);
	CHECK(PartIndex(first + 256, first) == 0);
	return 0;
}
