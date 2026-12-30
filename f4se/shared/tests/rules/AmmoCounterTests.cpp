#include "CounterLayout.h"

#include <cstdio>

#define CHECK(expr) do { if (!(expr)) { std::fprintf(stderr, "Failed at line %d: %s\n", __LINE__, #expr); return 1; } } while (false)

int main()
{
	using namespace AmmoCounter;
	LayoutRefresh<int> layout;
	int first{}, second{}, calls{};
	bool redraw{}, ok = true;
	auto show = [&](bool changed) {
		++calls;
		redraw = changed;
		return ok;
	};
	layout.Update(&first, 0, 0, show);
	CHECK(calls == 1 && redraw);
	layout.Update(&first, 0.25f, 0, show);
	CHECK(calls == 1);
	layout.Update(&first, 0.25f, 0, show);
	CHECK(calls == 2 && !redraw);
	layout.Update(&first, 0, 1, show);
	CHECK(calls == 3 && redraw);
	ok = false;
	layout.Update(&first, 0.51f, 1, show);
	CHECK(calls == 4 && !redraw);
	ok = true;
	layout.Update(&first, 1, 2, show);
	CHECK(calls == 4);
	layout.Update(&second, 0, 1, show);
	CHECK(calls == 5 && redraw);
	return 0;
}
