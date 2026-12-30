#include "AimCorrection.h"

#include <cstdio>

#define CHECK(expr) do { if (!(expr)) { std::fprintf(stderr, "Failed at line %d: %s\n", __LINE__, #expr); return 1; } } while (false)

int main()
{
	using namespace AimCorrection;
	const Flight fired{ true, 26000 };
	CHECK(Speed(26000, SpeedFactor(fired, { true, 12999 })) == 26000);
	CHECK(Speed(26000, SpeedFactor(fired, { true, 13000 })) == 13000);
	CHECK(Speed(26000, SpeedFactor(fired, { true, 13001 })) == 13001);
	CHECK(Speed(0, 2) == 0 && Speed(26000, SpeedFactor(fired, { false, 52000 })) == 26000);
	return 0;
}
