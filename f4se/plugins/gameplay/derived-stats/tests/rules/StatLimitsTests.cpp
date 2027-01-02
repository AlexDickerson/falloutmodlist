#include "StatLimits.h"

#include <cstdio>

#define CHECK(expr) do { if (!(expr)) { std::fprintf(stderr, "Failed at line %d: %s\n", __LINE__, #expr); return 1; } } while (false)

int main()
{
	using namespace StatLimits;
	CHECK(StartingPoints(0) == 7 && StartingPoints(7) == 7 && StartingPoints(33) == 33);
	CHECK(Drain(4, 0, 2) == 0 && Drain(4, 0.5f, 2) == 2);
	CHECK(Drain(4, 1, 2) == 2 && Drain(4, 1, 0) == 0);
	CHECK(!KeepReload(1, 1.25f, 1, 0.8f));
	CHECK(!KeepReload(0.8f, 1.25f, 1, 0.8f));
	CHECK(KeepReload(0.7f, 1.25f, 1, 0.8f));
	CHECK(KeepReload(1.25f, 1.25f, 1, 1.25f));
	return 0;
}
