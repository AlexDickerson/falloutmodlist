#include "GunHandling.h"

#include <cstdio>

#define CHECK(expr) do { if (!(expr)) { std::fprintf(stderr, "Failed at line %d: %s\n", __LINE__, #expr); return 1; } } while (false)

int main()
{
	using namespace GunHandling;
	CHECK(!LongGun("pistol") && !LongGun("magnum") && !LongGun("smg") && LongGun("rifle"));
	CHECK(Requirement(4, 1) == 3 && Requirement(4, 4) == 0 && Requirement(4, 5) == 0);
	CHECK(Drift(false, 0.15f, 1, true, 0.5f) == 0);
	CHECK(Drift(true, 0, 1, false, 0.5f) == 1);
	CHECK(Drift(true, 0.25f, 1, true, 0.5f) == 0.625f);
	return 0;
}
