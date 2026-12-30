#include "Json.h"

#include <cstdio>

int ExploredTests();
int PaletteTests();
int PartsTests();
int PoseTests();
int SlotsTests();
int WheelTests();
int AttachPointsTests();
int GhostTests();
int FitTests();
int PartMapTests();

int main()
{
	int        failures = 0;
	const auto text = [&](std::string_view a_in, std::string_view a_expected) {
		if (const auto out = JsonText(a_in); out != a_expected) {
			std::printf("FAILED: got %s, not %s\n", out.c_str(), std::string(a_expected).c_str());
			++failures;
		}
	};
	const auto row = [&](std::string_view a_in, bool a_ok, std::uint32_t a_list = 0, std::uint32_t a_row = 0) {
		RowRequest out;
		if (ParseRow(a_in, out) != a_ok || out.list != a_list || out.row != a_row) {
			std::printf("FAILED: row \"%s\"\n", std::string(a_in).c_str());
			++failures;
		}
	};

	text("", "\"\"");
	text("AK-74", "\"AK-74\"");
	text("7.62\" \"Mule\"", "\"7.62\\\" \\\"Mule\\\"\"");
	text("Weapons\\AK\\ak.nif", "\"Weapons\\\\AK\\\\ak.nif\"");
	text("a\nb", "\"a\\u000ab\"");
	text("Caf\xC3\xA9", "\"Caf\xC3\xA9\"");       // UTF-8 stays
	text("Caf\xE9", "\"Caf\\u00e9\"");            // Latin-1 is converted
	text("Caf\xC3", "\"Caf\\u00c3\"");            // cut off in the middle of a character

	row("3 17", true, 3, 17);
	row("0 0", true);
	row("", false);
	row("3", false);
	row("3 ", false);
	row(" 3", false);
	row("3 -1", false);
	row("3 4 5", false);
	row("3 4294967296", false);

	const auto rowCount = [&](std::string_view a_in, bool a_ok, std::uint32_t a_list = 0, std::uint32_t a_row = 0, std::uint32_t a_count = 0) {
		RowRequest    out;
		std::uint32_t count = 0;
		if (ParseRowCount(a_in, out, count) != a_ok || out.list != a_list || out.row != a_row || count != a_count) {
			std::printf("FAILED: row and count \"%s\"\n", std::string(a_in).c_str());
			++failures;
		}
	};
	rowCount("3 17 5", true, 3, 17, 5);
	rowCount("3 17", false);
	rowCount("3 17 0", false);
	rowCount("3 17 -1", false);
	rowCount("3 17 ", false);
	rowCount("3 17 5x", false);
	rowCount("3 17 4294967296", false);
	rowCount("1 3 17 5", false);
	rowCount("", false);

	const auto numbers = [&](std::string_view a_in, bool a_ok, std::array<std::uint32_t, 3> a_out = {}) {
		std::array<std::uint32_t, 3> out{};
		if (ParseNumbers(a_in, out) != a_ok || (a_ok && out != a_out)) {
			std::printf("FAILED: numbers \"%s\"\n", std::string(a_in).c_str());
			++failures;
		}
	};
	const auto base64 = [&](std::string_view a_in, std::string_view a_out) {
		if (Base64(reinterpret_cast<const std::uint8_t*>(a_in.data()), a_in.size()) != a_out) {
			std::printf("FAILED: base64 of \"%s\"\n", std::string(a_in).c_str());
			++failures;
		}
	};
	base64("", "");
	base64("f", "Zg==");
	base64("fo", "Zm8=");
	base64("foo", "Zm9v");
	base64("foobar", "Zm9vYmFy");
	base64("\xFB\xFF\xFE", "+//+");

	numbers("93465 0 2", true, { 93465, 0, 2 });
	numbers("4294967295 1 0", true, { 4294967295, 1, 0 });
	numbers("", false);
	numbers("1 2", false);
	numbers("1 2 ", false);
	numbers("1 2 3 ", false);
	numbers("1 2 3 4", false);
	numbers("1  2 3", false);
	numbers("1 -2 3", false);
	numbers("4294967296 2 3", false);

	return failures + ExploredTests() + PaletteTests() + PartsTests() + PoseTests() + SlotsTests() + WheelTests() + AttachPointsTests() + GhostTests() + FitTests() + PartMapTests();
}
