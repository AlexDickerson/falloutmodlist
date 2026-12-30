#include "ArmorPierce.h"

#include <cstdio>
#include <limits>

#define CHECK(expr) do { if (!(expr)) { std::fprintf(stderr, "Failed at line %d: %s\n", __LINE__, #expr); return 1; } } while (false)

int main()
{
	using namespace ArmorPierce;
	CHECK(!Valid(-1) && Valid(0) && Valid(25));
	CHECK(!Valid(std::numeric_limits<float>::infinity()));
	CHECK(!Valid(std::numeric_limits<float>::quiet_NaN()));
	float reduction = 0;
	Apply(reduction, 25);
	CHECK(reduction == 25);
	Apply(reduction, 0);
	CHECK(reduction == 25);
	return 0;
}
