#include "Clean.h"
#include "Rules.h"

#include <cstdio>

namespace
{
	int failed = 0;

	void Same(const std::string& a_got, const std::string& a_wanted, const char* a_what)
	{
		if (a_got != a_wanted) {
			std::printf("FAILED %s: got [%s], wanted [%s]\n", a_what, a_got.c_str(), a_wanted.c_str());
			++failed;
		}
	}
}

int main()
{
	const Clean::Names names{ "C:\\Users\\Jo Smith", "Jo Smith", "DESKTOP-9" };
	const auto         scrub = [&](std::string_view a_text) { return Clean::Scrub(a_text, names); };

	Same(scrub("at C:\\Users\\Jo Smith\\Documents\\a.log"), "at <user folder>\\Documents\\a.log", "user folder");
	Same(scrub("c:/users/jo smith/x"), "<user folder>/x", "forward slashes, any case");
	Same(scrub("\"C:\\\\Users\\\\Jo Smith\\\\x\""), "\"<user folder>\\\\x\"", "as in JSON");
	Same(scrub("D:\\Users\\Other Person\\mods"), "D:\\Users\\<user>\\mods", "another account");
	Same(scrub("C:\\Users\\Public\\x"), "C:\\Users\\Public\\x", "the shared folder stays");
	Same(scrub("Users\\ is a folder"), "Users\\<user>", "text after Users is taken, to be safe");
	Same(scrub("player Jo Smith on desktop-9."), "player <user> on <computer>.", "names");
	Same(scrub("Jo Smithson"), "Jo Smithson", "only whole words");
	Same(scrub("mail me: a.b+c@mail.example.com."), "mail me: <email>.", "email");
	Same(scrub("damage@range 5@2.0"), "damage@range 5@2.0", "not an email");
	Same(Clean::Scrub("to me", { "", "me", "" }), "to me", "short names are left");

	Same(Rules::Cut("one\ntwo\nthree\n", 8, true), "(the start is left out)\nthree\n", "a log keeps its end");
	Same(Rules::Cut("one\ntwo\nthree\n", 8, false), "one\ntwo\n(the rest is left out)\n", "a crash log keeps its start");

	const auto request = Rules::ReadRequest("a.log|screenshot.jpg|\nit broke\nhere");
	Same(std::to_string(request.left.size()) + " " + request.note, "2 it broke\nhere", "request");
	Same(std::to_string(Rules::ReadRequest("\nx").left.size()), "0", "nothing taken out");

	Same(Rules::JsonText("a\"\\\n\xC3\xA9\xE9"), "\"a\\\"\\\\\\u000a\xC3\xA9\\u00e9\"", "JSON");
	Same(Rules::Base64(reinterpret_cast<const std::uint8_t*>("Ma"), 2), "TWE=", "base64");
	Same(std::to_string(Rules::KeyCode(3)) + " " + std::to_string(Rules::KeyCode(9)), "119 0", "keys");

	if (failed == 0) {
		std::printf("all passed\n");
	}
	return failed == 0 ? 0 : 1;
}
