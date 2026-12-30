#include "CardValues.h"

#include <cstdio>
#include <string_view>

#define CHECK(expr) do { if (!(expr)) { std::fprintf(stderr, "Failed at line %d: %s\n", __LINE__, #expr); return 1; } } while (false)

int main()
{
	using namespace CardValues;
	std::vector<Row> rows;
	WeaponRows(rows, 0, -1, 0);
	ArmorRows(rows, 0, false, 0);
	AmmoDamage(rows, 0);
	CHECK(rows.empty());
	WeaponRows(rows, 4, 75, 2);
	CHECK(rows.size() == 3 && rows[0].label == "Strength" && rows[0].value == "4");
	CHECK(rows[1].label == "Noise" && rows[1].value == "75" && rows[2].label == "Electric part");
	rows.clear();
	ArmorRows(rows, 7, true, 3);
	AmmoDamage(rows, 50);
	CHECK(rows.size() == 3 && rows[0].label == "Endurance (full set)" && rows[0].value == "7");
	CHECK(rows[1].label == "Electric Threshold" && rows[2].value == "50");
	CHECK(std::string_view(ResistanceLabel(2)) == "Poison Resist");
	CHECK(std::string_view(ResistanceLabel(6)) == "Rad Resist" && !ResistanceLabel(4));
	CHECK(Energy(10.0f, 3) == 7 && Energy(3.0, 4) == 0 && Energy(3.0, 3) == 0);
	CHECK(Difference(4, 6, 3) == 1);
	CHECK(Displayed(1800, 10, 30) == 600 && Displayed(600, 10, 0) == 600);
	return 0;
}
