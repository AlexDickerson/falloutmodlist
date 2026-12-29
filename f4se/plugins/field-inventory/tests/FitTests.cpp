#include "Fit.h"

#include <cstdio>

int FitTests()
{
	using namespace Fit;

	int        failures = 0;
	const auto check = [&](bool a_ok, const char* a_what) {
		if (!a_ok) {
			std::printf("FAILED: %s\n", a_what);
			++failures;
		}
	};

	const auto pairs = ParsePairs(R"({"misfits": [["A.esp|0x810", "B b.esl|0x00000a"], ["A.esp|0x811","A.esp|0x812"]]})");
	check(pairs && pairs->size() == 2 && (*pairs)[0].first == Ref{ "A.esp", 0x810 } && (*pairs)[0].second == Ref{ "B b.esl", 0xA } && (*pairs)[1].second.second == 0x812, "two pairs");
	check(ParsePairs(R"({"misfits":[]})") && ParsePairs(R"({"misfits":[]})")->empty(), "no pairs");
	check(!ParsePairs(R"([["A.esp|0x810"]])"), "half a pair");
	check(!ParsePairs(R"([["A.esp|810","A.esp|0x811"]])") && !ParsePairs(R"([["A.esp|0x81g","A.esp|0x811"]])") && !ParsePairs(R"(["A.esp)"), "not IDs");
	return failures;
}
