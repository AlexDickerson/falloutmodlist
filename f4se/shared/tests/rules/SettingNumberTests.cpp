#include "SettingNumber.h"

#include <cstdio>

#define CHECK(expr) do { if (!(expr)) { std::fprintf(stderr, "Failed at line %d: %s\n", __LINE__, #expr); return 1; } } while (false)

int main()
{
	using namespace SettingNumber;
	float value = 75;
	for (auto text : { "", "10x", "-1", "101", "nan", "inf", "1e500" }) {
		CHECK(!Read(text, 100, value) && value == 75);
	}
	CHECK(Read("0", 100, value) && value == 0);
	CHECK(Read("0.4", 100, value) && value == 0.4f);
	CHECK(Read("100", 100, value) && value == 100);
	CHECK(!Read("101", 100, value) && value == 100);
	return 0;
}
