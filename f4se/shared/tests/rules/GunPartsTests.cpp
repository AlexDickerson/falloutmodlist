#include "GunParts.h"

#include <cstdio>
#include <sstream>

#define CHECK(expr) do { if (!(expr)) { std::fprintf(stderr, "Failed at line %d: %s\n", __LINE__, #expr); return 1; } } while (false)

int main()
{
	using namespace GunParts;
	Table table;
	const auto resolve = [](std::string_view file, std::uint32_t id) { return file == "A" ? id : 0u; };
	std::istringstream file{
		"# parts\r\n\nmuzzle|A|B|comp\r\nmuzzle|A|C|bare\nmuzzle|A|D|supp\n"
		"gun|A|1|Round|20|40\ngun|A|2|Round|40|40\nbarrel|A|1|A|B|80\n"
		"gun|Missing|3|Round|1|1\nmuzzle|Missing|4|flash\n"
		"gun|A|1|Round|20cm|40\nbarrel|A|1|A|B|\nmuzzle|A|B|unknown\n"
		"muzzle||B|flash\nmuzzle|A|Bx|flash\ngun|A|2\nother" };
	CHECK(table.Load(file, resolve) == 7);
	CHECK(table.Guns() == 2 && table.Muzzles() == 3);
	CHECK(!table.Find(3, {}));
	auto gun = table.Find(1, {});
	CHECK(gun && gun->ammo == "Round" && gun->Length() == 0.5f);
	const std::uint32_t parts[]{ 11, 12 };
	gun = table.Find(1, parts);
	CHECK(gun && gun->Length() == 2 && gun->device == Device::kCompensator);
	gun = table.Find(2, parts);
	CHECK(gun && gun->Length() == 1);
	const std::uint32_t suppressed[]{ 13, 11 };
	gun = table.Find(1, suppressed);
	CHECK(gun && gun->device == Device::kSuppressor);
	std::istringstream empty;
	CHECK(table.Load(empty, resolve) == 0 && !table.Find(1, {}) && table.Muzzles() == 0);
	return 0;
}
