#include "Conversation.h"
#include "Controls.h"

#include <cstdlib>
#include <iostream>
#include <set>

namespace
{
	void Check(bool ok)
	{
		if (!ok) {
			std::cerr << "Dialogue Deck test failed\n";
			std::exit(1);
		}
	}
}

int main()
{
	using namespace std::chrono_literals;
	Deck::Diagnostic test;
	Check(!test.Allow(true, false));
	test.enabled = true;
	Check(!test.Allow(true, true) && !test.Allow(false, false));
	Check(Deck::Blocks("DialogueMenu", false) && !Deck::Blocks("DialogueMenu", true));
	Check(Deck::Blocks("BarterMenu", true) && Deck::Blocks("PauseMenu", true));
	test.setting = 3;
	for (unsigned i = 0; i < 6; ++i) {
		Check(test.Allow(true, false));
		test.Begin();
		Check(test.active && test.mode == i % 3);
		test.active = false;
	}
	for (unsigned i = 0; i < 3; ++i) {
		test.setting = i;
		test.Begin();
		test.Begin();
		Check(test.mode == i);
	}
	test.setting = 4;
	Check(!test.Allow(true, false));
	Check(Deck::Movement('W', "") && Deck::Movement('S', ""));
	Check(Deck::Movement(0, "Forward") && Deck::Movement(0, "Strafe Left"));
	Check(!Deck::Movement(0, "Activate") && !Deck::Movement(27, ""));
	float held = 1.0F, analog = 0.5F, released = 0.0F;
	{
		Deck::NeutralMovement input;
		input.Hold(held);
		input.Hold(analog);
		input.Hold(released);
		Check(held == 0 && analog == 0 && released == 0);
	}
	Check(held == 1.0F && analog == 0.5F && released == 0);
	const Deck::Keys defaults;
	Check(defaults.Size(219) == 7 && defaults.Size(221) == 14);
	Check(!defaults.Size(118) && !defaults.Size(119));
	Check(Deck::Keys{ 65, 66 }.Size(66) == 14);
	Check(!Deck::Keys{ 65, 65 }.Size(65));
	for (int reserved : { 0, 27, 112, 113, 114, 115, 118, 119, 256 }) {
		Check(!Deck::Keys{ reserved, 66 }.Size(reserved));
	}

	for (auto name : { "HUDMenu", "ButtonBarMenu", "CursorMenu", "DearModdingUI_Frame", "PrismaUI_FocusMenu" }) {
		Check(!Deck::Competes(name));
	}
	for (auto name : { "DialogueMenu", "PauseMenu", "BarterMenu", "ContainerMenu", "PipboyMenu", "WorkshopMenu" }) {
		Check(Deck::Competes(name));
	}
	Check(Deck::Context{}.Reason().empty());
	Check(Deck::Context{ .dead = true, .menu = true }.Reason() == "death");
	Check(Deck::Context{ .dialogue = true, .menu = true }.Reason() == "dialogue");
	Check(Deck::Context{ .menu = true }.Reason() == "menu");
	Check(Deck::Context{ .invalid = true }.Reason() == "unavailable");
	Check(Deck::Context{ .timedOut = true }.Reason() == "page timeout");
	Check(Deck::Context{ .lostFocus = true }.Reason() == "lost keyboard");

	Deck::Focus focus;
	Check(!focus.Lost(false, 50ms));
	Check(focus.Lost(false, 1100ms));
	Check(!focus.Lost(true, 100ms));
	Check(focus.Lost(false, 120ms));

	Deck::Escape esc;
	const auto now = Deck::Escape::Clock::now();
	Check(!esc.Filter(true, true, false, now));
	Check(!esc.Filter(false, false, false, now));
	Check(!esc.Filter(true, true, true, now));
	esc.Page(now);
	Check(esc.Filter(false, true, false, now + 1s));
	Check(esc.Filter(false, false, false, now + 2s));
	Check(!esc.Filter(false, false, false, now + 2s));
	esc.Page(now);
	Check(!esc.Filter(true, true, false, now + 5ms));
	Check(esc.Filter(false, false, false, now + 30ms));
	esc.Page(now);
	Check(esc.Filter(false, false, false, now + 300ms));
	esc.Page(now);
	Check(!esc.Filter(true, true, false, now + 1s));
	Check(!esc.Filter(false, false, false, now + 2s));

	struct Input { bool omit; Input* next; };
	Input e{ true, nullptr }, d{ false, &e }, c{ true, &d }, b{ true, &c }, a{ false, &b };
	auto omit = [](Input& i) { return i.omit; };
	Deck::ForwardInput(&a, omit, [&](Input* first) { Check(first == &a && a.next == &d && !d.next); });
	Check(a.next == &b && b.next == &c && c.next == &d && d.next == &e);
	Deck::ForwardInput(&b, omit, [&](Input* first) { Check(first == &d && !d.next); });
	Deck::ForwardInput(&e, omit, [](Input* first) { Check(!first); });
	Check(b.next == &c && c.next == &d && d.next == &e);

	using Deck::Event;
	Deck::Conversation node;
	Check(!node.Start(7, false, true, false));
	Check(!node.Start(7, false, false, true));
	Check(!node.Start(7, true, false, false));
	Check(!node.Start(30, true, true, false));
	Check(!node.count && node.Receive("0:shown") == Event::ignored);

	for (int n : { 7, 14 }) {
		Check(node.Start(n, true, true, false));
		const auto late = node.Message("shown");
		Check(node.Receive(node.Message("1")) == Event::ignored);
		Check(node.Receive(node.Message("leave")) == Event::leave);
		Check(node.Start(n, true, true, false));
		Check(node.Receive(late) == Event::ignored && node.waiting);
		Check(node.Receive(node.Message("shown")) == Event::focus);
		Check(node.Receive(node.Message("shown")) == Event::ignored);
		const auto stale = node.Message("7");
		Check(node.Receive(node.Message("skip")) == Event::advance && node.line == 2);
		Check(node.Receive(stale) == Event::ignored);
		Check(node.Receive(node.Message("skip")) == Event::ignored);
		const auto cancelled = node.Receive(node.Message("leave"));
		Check(cancelled == Event::leave && !node.count && node.Probe(cancelled, true, true, true).empty());

		std::set<int> reached;
		for (int id = 1; id <= n; ++id) {
			if (id == 5) {
				continue;
			}
			Check(node.Start(n, true, false, true));
			Check(!node.Start(n, true, false, true));
			for (auto bad : { "5", "0", "-1", "15", "1x", "01", "" }) {
				const auto rejected = node.Receive(node.Message(bad));
				Check(rejected == Event::ignored && node.Probe(rejected, true, true, true).empty());
			}
			Check(!node.result && node.count == n);
			if (n == 7) {
				Check(node.Receive(node.Message("14")) == Event::ignored);
			}
			const auto json = node.Page();
			Check(json.find("\"id\":5,\"label\":\"Option 5\",\"enabled\":false") != std::string::npos);
			Check(json.ends_with("\"id\":" + std::to_string(n) + ",\"label\":\"Option " + std::to_string(n) + "\",\"enabled\":true}]}"));
			const auto select = node.Message(std::to_string(id));
			const auto accepted = node.Receive(select);
			Check(accepted == Event::result);
			Check(node.Probe(accepted, true, true, true) == "player.additem f " + std::to_string(id));
			Check(node.Probe(accepted, false, true, true).empty());
			Check(node.Probe(accepted, true, false, true).empty());
			Check(node.Probe(accepted, true, true, false).empty());
			Check(node.result == 100 + id && reached.insert(node.result).second && !node.count);
			Check(node.Receive(select) == Event::ignored);
		}
		std::cout << n << " choices, last result " << node.result << ", all checks passed\n";
	}
}
