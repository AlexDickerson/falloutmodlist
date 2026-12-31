#include "Outfit.h"

int main()
{
	using namespace Outfit;
	static_assert(Decide(false, false, true) == Action::install);
	static_assert(Decide(false, false, false) == Action::refuse);
	static_assert(Decide(true, false, true) == Action::standDown);
	static_assert(Decide(false, true, true) == Action::standDown);
	static_assert(Decide(true, true, false) == Action::standDown);
}
