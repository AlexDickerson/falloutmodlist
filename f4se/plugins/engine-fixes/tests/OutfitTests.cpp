#include "Outfit.h"

int main()
{
	using namespace Outfit;
	static_assert(Decide(false, false, 0xE8, true) == Action::refuse);
	static_assert(Decide(false, false, 0x90, true) == Action::refuse);
	static_assert(Decide(false, false, 0xE9, true) == Action::install);
	static_assert(Decide(false, false, 0xE9, false) == Action::refuse);
	static_assert(Decide(true, false, 0xE9, true) == Action::standDown);
	static_assert(Decide(false, true, 0xE9, true) == Action::standDown);
	static_assert(Decide(true, true, 0xE9, false) == Action::standDown);
}
