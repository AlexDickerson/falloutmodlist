#include "Verdict.h"

#include <cstdio>

int main()
{
	int        failures = 0;
	const auto check = [&](const char* a_name, const Hits& a_hits, float a_share, Icon a_expected) {
		if (const auto icon = a_hits.Verdict(a_share); icon != a_expected) {
			std::printf("FAILED: %s gave %d, not %d\n", a_name, static_cast<int>(icon), static_cast<int>(a_expected));
			++failures;
		}
	};

	check("nothing", {}, 0.1f, Icon::None);
	check("bare target", { 50, 50, 0, 0, 0.1f }, 0.1f, Icon::None);
	check("armor too weak", { 50, 30, 20, 20, 0.1f }, 0.1f, Icon::None);
	check("only the minimum", { 50, 5, 80, 80, 0.1f }, 0.1f, Icon::Blocked);
	check("exactly the threshold", { 50, 5, 50, 50, 0.1f }, 0.1f, Icon::Blocked);
	check("wider cutoff", { 50, 20, 30, 30, 0.1f }, 0.5f, Icon::Blocked);
	check("cutoff below the minimum", { 50, 10, 80, 80, 0.2f }, 0.1f, Icon::Blocked);
	check("pierced", { 50, 50, 20, 0, 0.1f }, 0.1f, Icon::Pierced);
	check("partly pierced", { 50, 40, 35, 10, 0.1f }, 0.1f, Icon::None);
	check("pierced, wide cutoff", { 50, 50, 20, 0, 0.1f }, 1.0f, Icon::Pierced);

	return failures;
}
