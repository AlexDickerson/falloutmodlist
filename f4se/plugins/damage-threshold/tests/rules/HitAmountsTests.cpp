#include "HitAmounts.h"

#include <cstdio>

#define CHECK(expr) do { if (!(expr)) { std::fprintf(stderr, "Failed at line %d: %s\n", __LINE__, #expr); return 1; } } while (false)

int main()
{
	using namespace HitAmounts;
	CHECK(BeforeArmor(10, 0.5f, 8) == 20 && BeforeArmor(0, 0, 8) == 8);
	CHECK(GameShare(0, 0) == 1 && GameShare(30, 40) == 0.75f);
	CHECK(Stopped(40, 1) == 0 && Stopped(40, 0.75f) == 10);
	CHECK(Stopped(200, 0.05f) == 190);
	CHECK(200 - 10 * ThresholdCount(8, 1) == 120);
	CHECK(200 - 20 * ThresholdCount(8, 1) == 40);
	CHECK(20 * ThresholdCount(1, 4) == 5);
	return 0;
}
