#include "Conversation.h"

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
