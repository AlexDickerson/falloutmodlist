#include "Mailbox.h"
#include "Order.h"
#include "Presses.h"
#include "Shader.h"

#define NOMINMAX
#include <Windows.h>

#include <d3dcompiler.h>

#include <array>
#include <cstdio>
#include <fstream>
#include <iterator>

namespace fs = std::filesystem;

namespace
{
	int failures = 0;

	void Check(bool a_passed, const char* a_what)
	{
		if (!a_passed) {
			std::printf("FAILED: %s\n", a_what);
			++failures;
		}
	}

	void Write(const fs::path& a_path, std::string_view a_text)
	{
		std::ofstream(a_path, std::ios::binary) << a_text;
	}

	std::string Read(const fs::path& a_path)
	{
		std::ifstream file(a_path, std::ios::binary);
		return { std::istreambuf_iterator<char>(file), {} };
	}

	bool Contains(const fs::path& a_path, std::string_view a_text)
	{
		return Read(a_path).find(a_text) != std::string::npos;
	}

	void CheckPresses()
	{
		using namespace Presses;
		const auto sprint = Parse("Forward+Sprint 3");
		Check(sprint && sprint->buttons == std::vector<Button>{ { "Forward" }, { "Sprint" } } && sprint->seconds == 3.0, "read two controls");
		const auto key = Parse("78");
		Check(key && key->buttons == std::vector<Button>{ { "", 78 } } && key->seconds == 0.1, "read a key by number");
		const auto accept = Parse("13:Accept 0.5");
		Check(accept && accept->buttons == std::vector<Button>{ { "Accept", 13 } }, "read a key with a menu's name for it");
		Check(!Parse("") && !Parse("Sprint x") && !Parse("Sprint 0") && !Parse("Sprint 61") && !Parse("A++B") && !Parse("a:B"), "refuse bad orders");

		Schedule tap;
		tap.Add(*Parse("PrimaryAttack 0.01"), 10.0);
		auto events = tap.Frame(10.05);
		Check(events.size() == 1 && events[0].value == 1.0f && events[0].held == 0.0f, "a tap shorter than a frame still goes down");
		events = tap.Frame(10.07);
		Check(events.size() == 1 && events[0].value == 0.0f && events[0].held > 0.0f && tap.Idle(), "and comes up in the next frame");

		Schedule both;
		both.Add(*sprint, 0.0);
		Check(both.Frame(0.0).size() == 1 && both.Frame(0.1).size() == 1, "the second button waits");
		events = both.Frame(0.25);
		Check(events.size() == 2 && events[0].held > 0.0f && events[1].held == 0.0f && events[1].button.control == "Sprint", "then goes down");
		Check(both.Frame(3.1).size() == 2 && !both.Idle(), "the last one is held for the whole time");
		events = both.Frame(3.3);
		Check(events.size() == 2 && events[0].value == 0.0f && events[1].value == 0.0f && both.Idle(), "both come up together");

		const auto turn = ParseTurn("600 -90 0.5");
		Check(turn && turn->right == 600.0 && turn->down == -90.0 && turn->seconds == 0.5, "read a turn");
		Check(!ParseTurn("") && !ParseTurn("600 0") && !ParseTurn("600 0 0") && !ParseTurn("600 0 61") && !ParseTurn("a 0 1") && !ParseTurn("1 2 3 4"), "refuse bad turns");
		for (const double frame : { 0.007, 0.033, 0.4 }) {
			Mouse mouse;
			mouse.Add(*turn, 10.0);
			Moved all;
			for (double now = 10.0; now < 11.0; now += frame) {
				const auto moved = mouse.Frame(now);
				all.right += moved.right;
				all.down += moved.down;
			}
			Check(all.right == 300 && all.down == -45, "a turn has all its counts at any frame rate, and ends");
		}
	}

	void CheckOrders()
	{
		const auto refused = [](std::string_view a_text) { return !Order::Parse(a_text).second.empty(); };

		const auto [gun, error] = Order::Parse("[COD]SIG-Family.esp 0001F7 | My Mod.esp 22A | views=side, front | scale=12.5 | as=x-1 | bare");
		Check(error.empty() && gun.item == Order::Form{ "[COD]SIG-Family.esp", 0x1F7 } && gun.parts == std::vector<Order::Form>{ { "My Mod.esp", 0x22A } }, "read a gun and a part");
		Check(gun.views.size() == 2 && gun.views[1].name == "front" && gun.scale == 12.5f && gun.name == "x-1" && gun.bare, "read the options");
		Check(Order::Parse("model=Weapons\\a.nif | width=640").first.model == "Weapons\\a.nif", "read a model file");
		const auto outfit = Order::Parse("a.esp 1 | b.esp 2 | worn | female").first;
		Check(outfit.worn && outfit.female && outfit.parts.size() == 1 && outfit.views.empty(), "read an outfit");
		Check(refused("") && refused("a.esp") && refused("a.esp 0") && refused("a.esp 1 |") && refused("a.esp 1 | model=b.nif"), "refuse bad items");
		Check(refused("a.esp 1 | views=inside") && refused("a.esp 1 | as=../x") && refused("a.esp 1 | width=9999") && refused("a.esp 1 | scale=nan"), "refuse bad options");

		const auto [gifts, wrong] = Order::ParseGifts("My Mod.esp 22A x3 | xyz.esp 1");
		Check(wrong.empty() && gifts.size() == 2 && gifts[0].form == Order::Form{ "My Mod.esp", 0x22A } && gifts[0].count == 3 && gifts[1].form.plugin == "xyz.esp" && gifts[1].count == 1, "read gifts and their counts");
		Check(!Order::ParseGifts("").second.empty() && !Order::ParseGifts("a.esp 1 x0").second.empty() && !Order::ParseGifts("a.esp 1 |").second.empty() && !Order::ParseGifts("a.esp x2").second.empty(), "refuse bad gifts");
	}

	// The game compiles these only when a picture is asked for, so a mistake would show late.
	void CheckShaders()
	{
		constexpr std::array NAMES{ "HAS_UV", "HAS_NORMAL", "HAS_TANGENT", "HAS_COLOR", "HAS_SKIN" };
		const auto           compiles = [&](const char* a_entry, const char* a_target, unsigned a_kinds) {
			std::vector<D3D_SHADER_MACRO> defines;
			for (unsigned i = 0; i < NAMES.size(); ++i) {
				if (a_kinds & (1u << i)) {
					defines.push_back({ NAMES[i], "1" });
				}
			}
			defines.push_back({ nullptr, nullptr });
			ID3DBlob*  code{ nullptr };
			ID3DBlob*  errors{ nullptr };
			const auto result = D3DCompile(Draw::SHADER.data(), Draw::SHADER.size(), nullptr, defines.data(), nullptr, a_entry, a_target, 0, 0, &code, &errors);
			if (FAILED(result) && errors) {
				std::printf("%s\n", static_cast<const char*>(errors->GetBufferPointer()));
			}
			return SUCCEEDED(result);
		};
		Check(compiles("PS", "ps_5_0", 0), "compile the pixel shader");
		for (unsigned kinds = 0; kinds < 1u << NAMES.size(); ++kinds) {
			Check(compiles("VS", "vs_5_0", kinds), "compile a vertex shader");
		}
	}
}

int main()
{
	using Commands = std::vector<std::string>;
	Check(Mailbox::ParseCommands("\xEF\xBB\xBF  help foo \r\n\r\n# note\n\tplayer.getav health") == Commands{ "help foo", "player.getav health" }, "parse commands");
	Check(Mailbox::ParseCommands("\n \r\n").empty(), "parse nothing");

	Check(Mailbox::JsonString("a\"b\\c\n\t") == R"("a\"b\\c\n\u0009")", "escape JSON");
	Check(Mailbox::JsonString("caf\xC3\xA9") == "\"caf\xC3\xA9\"", "keep UTF-8");
	Check(Mailbox::JsonString("caf\xE9") == R"("caf\u00e9")", "read other text as Latin-1");
	Check(Mailbox::JsonString("\xED\xA0\x80") == R"("\u00ed\u00a0\u0080")", "reject surrogates");

	const auto root = fs::temp_directory_path() / "console-bridge-tests";
	fs::remove_all(root);
	Mailbox::Box box(root);
	box.Open();
	Check(!box.Take(), "empty inbox");

	Write(root / "inbox" / "one.txt", "first\nsecond\n");
	Write(root / "inbox" / "two.tmp", "half written");
	const auto request = box.Take();
	Check(request && request->id == "one" && request->commands.size() == 2, "take a request");
	Check(fs::exists(root / "running" / "one.txt") && !fs::exists(root / "inbox" / "one.txt"), "claim it");
	Check(!box.Take(), "ignore other files");
	if (request) {
		box.Finish(*request, { { "first", "", "line\n" }, { "second", "not run", "" } });
	}
	Check(Read(root / "outbox" / "one.json") ==
			  "{\"id\":\"one\",\"error\":\"\",\"results\":[\n"
			  "{\"command\":\"first\",\"error\":\"\",\"output\":\"line\\n\"},\n"
			  "{\"command\":\"second\",\"error\":\"not run\",\"output\":\"\"}]}\n",
		"write the response");
	Check(!fs::exists(root / "running" / "one.txt"), "clear the running request");

	Write(root / "inbox" / "empty.txt", "# nothing\n");
	Write(root / "inbox" / "wide.txt", std::string_view("h\0i\0", 4));
	Check(!box.Take(), "refuse unusable requests");
	Check(Contains(root / "outbox" / "empty.json", "no commands"), "explain an empty request");
	Check(Contains(root / "outbox" / "wide.json", "not plain text"), "explain a UTF-16 request");

	Write(root / "inbox" / "old.txt", "qqq");
	Write(root / "running" / "crashed.txt", "boom");
	box.SetReady("1.10.163.0");
	box.Open();
	Check(!box.Take() && Contains(root / "outbox" / "old.json", "before the game started"), "drop old requests");
	Check(Contains(root / "outbox" / "crashed.json", "crashed"), "report a crash");
	Check(!fs::exists(root / "ready.json"), "clear the ready file");

	CheckPresses();
	CheckOrders();
	CheckShaders();

	fs::remove_all(root);
	std::printf(failures ? "%d failed\n" : "all passed\n", failures);
	return failures ? 1 : 0;
}
