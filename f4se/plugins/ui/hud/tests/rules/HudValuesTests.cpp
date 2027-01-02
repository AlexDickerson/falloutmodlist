#include "HudValues.h"

#include <cstdio>

#define CHECK(expr) do { if (!(expr)) { std::fprintf(stderr, "Failed at line %d: %s\n", __LINE__, #expr); return 1; } } while (false)

int main()
{
	using namespace HudValues;
	CHECK(Health(0, 0) == 1 && Health(50, 100) == 0.5f);
	CHECK(Share(-1, 100) == 0 && Share(100, 100) == 1 && Share(101, 100) == 1);
	std::vector<Draw::Follower> followers;
	CHECK(!ShowFollowers(followers, true));
	followers.resize(2);
	CHECK(!ShowFollowers(followers, false) && ShowFollowers(followers, true));
	followers[1].health = 0.5;
	CHECK(ShowFollowers(followers, false));

	const auto x = [](std::string_view rounds) {
		return RoundsX(200, 200 - Text::Width(rounds, 44), 200, 44);
	};
	CHECK(x("1") == x("123") && x("1234") < x("123"));
	CHECK(MarksWidth(false, false, false, false) == 0);
	CHECK(MarksWidth(true, false, true, false) == 2 * MarksWidth(true, false, false, false));

	CHECK(Panel(true, 2, false, Modules({})) == R"({"on":true,"slots":2,"swap":false,"modules":[]})");
	const auto list = Modules({ Implant::kEnemy | Implant::kStealth, Implant::kStealth });
	CHECK(list.starts_with(R"({"id":2,)") && list.ends_with(R"("fitted":true})"));
	CHECK(list.find(R"("fitted":false},{"id":3,)") != std::string::npos);
	int out{}, in{};
	CHECK(!ReadSwap("swap", "", out, in) && !ReadSwap("swap", "2", out, in));
	CHECK(!ReadSwap("other", "2 3", out, in));
	CHECK(ReadSwap("swap", "2 3", out, in) && out == 2 && in == 3);
	return 0;
}
