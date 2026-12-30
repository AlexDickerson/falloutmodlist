#include "NoiseReading.h"

#include <cstdio>

#define CHECK(expr) do { if (!(expr)) { std::fprintf(stderr, "Failed at line %d: %s\n", __LINE__, #expr); return 1; } } while (false)

int main()
{
	using namespace NoiseReading;
	int noise = 200;
	CHECK(!Read("75dB", 1000, noise) && noise == 200);
	CHECK(Read("75.0", 1000, noise) && noise == 75);
	CHECK(Read("0", 1000, noise) && noise == 0);
	CHECK(Read("1000", 1000, noise) && noise == 1000);
	CHECK(!Read("1001", 1000, noise) && noise == 1000);
	CHECK(Silent(0) == 0 && Silent(1) == 10 && Silent(0.5f) == 5);
	return 0;
}
