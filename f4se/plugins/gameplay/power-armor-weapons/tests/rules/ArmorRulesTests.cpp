#include "ArmorRules.h"

#include <cstdio>

#define CHECK(expr) do { if (!(expr)) { std::fprintf(stderr, "Failed at line %d: %s\n", __LINE__, #expr); return 1; } } while (false)

int main()
{
	using namespace ArmorRules;
	using namespace std::chrono_literals;
	CHECK(SneakScale(0) == 0 && SneakScale(50) == 0.5f);
	CHECK(SneakScale(100) == 1 && SneakScale(101) == 1);
	Recent last;
	Clock::time_point start{};
	CHECK(!RecentlyEnforced(last, 1, start));
	CHECK(RecentlyEnforced(last, 1, start + 1s));
	CHECK(!RecentlyEnforced(last, 2, start + 1s));
	CHECK(RecentlyEnforced(last, 1, start + 2s));
	CHECK(!RecentlyEnforced(last, 1, start + 2001ms));
	CHECK(RecentlyEnforced(last, 2, start + 2001ms));
	return 0;
}
