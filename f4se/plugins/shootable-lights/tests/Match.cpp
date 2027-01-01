#include "../src/Match.h"
#include <cassert>

int main()
{
	using namespace lamps;
	static_assert(bullet(true, true, true, 0x10000, false, 13000));
	static_assert(!bullet(false, true, true, 0x10000, false, 15000));
	static_assert(!bullet(true, true, false, 0x10000, false, 15000));
	static_assert(!bullet(true, true, true, 0x40000, false, 15000));
	static_assert(!bullet(true, true, true, 0x10002, false, 15000));
	static_assert(!bullet(true, true, true, 0x10000, true, 15000));
	static_assert(!bullet(true, true, true, 0x10000, false, 12999));
	const Fixture lamp{ 1, {}, { -10, -10, -10 }, { 10, 10, 10 }, true };
	const Fixture desk{ 2, { 50, 0, -100 }, { 40, -10, -110 }, { 60, 10, -90 }, false };
	const Source light{ 3, { 0, 0, -100 }, false };
	const Panel floor{ 4, { 0, 0, -50 }, { 100, 100, 5 },
		{ Point{ 1, 0, 0 }, Point{ 0, 1, 0 }, Point{ 0, 0, 1 } } };
	const Panel wall{ 5, { 25, 0, -100 }, { 100, 100, 5 },
		{ Point{ 0, 0, 1 }, Point{ 0, 1, 0 }, Point{ -1, 0, 0 } } };
	Candidate c{};
	auto observe = [&](ID id, Candidate value) { assert(id == lamp.id); c = value; };
	const Fixture owners[]{ lamp, desk };
	const Source sources[]{ light };
	const Panel floors[]{ floor }, walls[]{ wall };
	assert(match(desk, sources, owners, {}, observe).empty());
	assert(match(lamp, sources, owners, floors, observe).empty() && c.panel == 4);
	assert(match(lamp, sources, owners, {}, observe).empty() && c.sharedWith == 2);
	assert(match(lamp, sources, owners, walls, observe).size() == 1 && !c.panel && !c.sharedWith);
	assert(!floor.separates({ 101, 0, 0 }, { 101, 0, -100 }));
	assert(!floor.separates({}, { 0, 0, -55 }));
	assert(inColumn(lamp, { 6, { 74, 0, -210 }, false }, c));
	assert(!inColumn(lamp, { 6, { 74, 11, 0 }, false }, c));
	assert(!inColumn(lamp, { 6, { 0, 0, -211 }, false }, c));
	assert(!inColumn(lamp, { 6, { 0, 0, 75 }, false }, c));
	const Source many[]{ light, { 9, { 30, 0, 0 }, true }, { 8, {}, false }, { 7, {}, false } };
	auto result = match(lamp, many, {}, {}, observe);
	assert(result.size() == 3 && result[0].light == 9 && result[1].light == 7 && result[2].light == 8);
}
