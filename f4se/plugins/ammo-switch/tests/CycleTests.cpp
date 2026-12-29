#include "SavedChoices.h"

#include <map>
#include <optional>

namespace
{
	struct Record
	{
		mutable unsigned next{ 0 };
		unsigned words{ 5 };
		std::uint32_t count{ 2 };

		template <class T>
		std::size_t ReadRecordData(T& a_value) const
		{
			if (next >= words) {
				return 0;
			}
			a_value = static_cast<T>(next ? next % 3 + 1 : count);
			++next;
			return sizeof(T);
		}

		std::optional<std::uint32_t> ResolveFormID(std::uint32_t a_id) const { return a_id + 10; }
	};
}

#include "Cycle.h"

#include <cstdio>
#include <set>

int main()
{
	int standard = 0, ap = 0, hp = 0, other = 0;
	const std::vector<int*> group{ &standard, &ap, &hp };

	std::set<int*> stock{ &standard, &ap, &hp };
	const auto     inStock = [&](int* a_ammo) { return stock.contains(a_ammo); };

	int        failures = 0;
	const auto check = [&](bool a_ok, const char* a_what) {
		if (!a_ok) {
			std::printf("FAILED: %s\n", a_what);
			++failures;
		}
	};

	std::map<std::uint32_t, std::uint32_t> choices;
	const auto load = [&](Record a_record, std::uint32_t a_length = 20) {
		return SavedChoices::Read(a_record, a_length, choices);
	};
	check(load({}) && choices.size() == 2 && choices.at(12) == 13, "two saved choices resolve");
	check(!load({ 0, 4 }) && choices.empty(), "missing final value leaves nothing to save");
	check(!load({ 0, 0 }) && !load({}, 4) && !load({ 0, 5, 65537 }, 4 + 65537 * 8), "missing or impossible count");

	check(NextAmmo(group, &standard, inStock) == &ap, "goes to the next type");
	check(NextAmmo(group, &hp, inStock) == &standard, "wraps around");
	check(NextAmmo<int>(group, nullptr, inStock) == &standard, "no current ammo starts at the top");
	check(NextAmmo(group, &other, inStock) == &standard, "unlisted current ammo starts at the top");

	stock = { &standard, &hp };
	check(NextAmmo(group, &standard, inStock) == &hp, "skips a type that is out of stock");
	stock = { &standard };
	check(NextAmmo(group, &standard, inStock) == nullptr, "nothing else carried");
	check(NextAmmo(group, &ap, inStock) == &standard, "leaves a type that ran out");
	stock.clear();
	check(NextAmmo(group, &ap, inStock) == nullptr, "nothing carried");
	check(NextAmmo<int>({}, &ap, inStock) == nullptr, "empty group");

	return failures;
}
