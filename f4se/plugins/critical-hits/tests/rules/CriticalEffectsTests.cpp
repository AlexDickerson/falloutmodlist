#include "CriticalEffects.h"

#include <cstdio>

#define CHECK(expr) do { if (!(expr)) { std::fprintf(stderr, "Failed at line %d: %s\n", __LINE__, #expr); return 1; } } while (false)

int main()
{
	using namespace CriticalEffects;
	CHECK(Chance(5, true, 3) == 8 && Chance(5, false, 3) == 5);
	CHECK(Refill(0, 10) == 0 && Refill(9, 10) == 9);
	CHECK(Refill(10, 10) == 10 && Refill(11, 10) == 10);
	CHECK(LimbDamage(24, 0) == 24 && LimbDamage(24, 1) == 24);
	CHECK(LimbDamage(24, 8) == 3);
	CHECK(CoverDuration(2, 11, 10, 3) == 4);
	CHECK(CoverDuration(6, 11, 10, 3) == 6);
	return 0;
}
