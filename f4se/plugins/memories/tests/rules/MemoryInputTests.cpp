#include "MemoryInput.h"

#include <cstdio>

#define CHECK(expr) do { if (!(expr)) { std::fprintf(stderr, "Failed at line %d: %s\n", __LINE__, #expr); return 1; } } while (false)

int main()
{
	using namespace MemoryInput;
	CHECK(!Number("") && !Number("8s") && !Number("oops"));
	CHECK(Number("0") == 0 && Number("8") == 8 && Number("-1.5") == -1.5);
	CHECK(RewardID("00000F") == 15 && RewardID(" 00000F ") == 15);
	CHECK(!RewardID("") && !RewardID("00000G") && !RewardID("0x0F") && !RewardID("00000F|1"));
	CHECK(!ValidLength(0) && ValidLength(1) && ValidLength(256) && !ValidLength(257));
	CHECK(Missing({}).empty());
	CHECK(Missing({ "A" }).find("needs A,") != std::string::npos);
	CHECK(Missing({ "A", "B", "C" }).find("needs A and 2 more") != std::string::npos);
	return 0;
}
