#pragma once

#include <array>
#include <string>
#include <string_view>

namespace Deck
{
	// Test-only destinations. A row's display position is never a native dialogue slot.
	struct Reply
	{
		int  id;
		int  destination;
		bool enabled;
	};

	inline constexpr std::array<Reply, 14> replies{ {
		{ 1, 101, true }, { 2, 102, true }, { 3, 103, true }, { 4, 104, true },
		{ 5, 105, false }, { 6, 106, true }, { 7, 107, true }, { 8, 108, true },
		{ 9, 109, true }, { 10, 110, true }, { 11, 111, true }, { 12, 112, true },
		{ 13, 113, true }, { 14, 114, true }
	} };

	enum class Event { ignored, focus, advance, result, leave };

	struct Conversation
	{
		unsigned token{};
		int      count{};
		int      line{};
		int      result{};
		int      selection{};
		bool     waiting{};

		void Close()
		{
			count = 0;
			waiting = false;
		}

		bool Start(int size, bool enabled, bool ready, bool driver)
		{
			if (!enabled || (!ready && !driver) || (size != 7 && size != 14) || count) {
				return false;
			}
			++token;
			count = size;
			result = 0;
			selection = 0;
			line = 1;
			waiting = !driver;
			return true;
		}

		std::string Message(std::string_view action) const
		{
			return std::to_string(token) + ":" + std::string(action);
		}

		Event Receive(std::string_view message)
		{
			if (!count) {
				return Event::ignored;
			}
			if (message == Message("leave")) {
				Close();
				return Event::leave;
			}
			if (waiting) {
				if (message != Message("shown")) {
					return Event::ignored;
				}
				waiting = false;
				return Event::focus;
			}
			if (message == Message("skip") && line == 1) {
				++line;
				++token;
				return Event::advance;
			}
			for (int i = 0; i < count; ++i) {
				const auto& reply = replies[i];
				if (reply.enabled && message == Message(std::to_string(reply.id))) {
					selection = reply.id;
					result = reply.destination;
					Close();
					return Event::result;
				}
			}
			return Event::ignored;
		}

		// Only a validated transition can change the disposable test character.
		std::string Probe(Event event, bool driver, bool isolated, bool enabled) const
		{
			if (event != Event::result || !driver || !isolated || !enabled || !selection) {
				return {};
			}
			return "player.additem f " + std::to_string(selection);
		}

		// All strings in this fixture are fixed literals or decimal integers.
		std::string Page() const
		{
			std::string json = "{\"session\":" + std::to_string(token) +
			                   ",\"speaker\":\"Speaker\",\"line\":\"Speaker line " + std::to_string(line) +
			                   "\",\"options\":[";
			for (int i = 0; i < count; ++i) {
				const auto& reply = replies[i];
				const auto id = std::to_string(reply.id);
				if (i) {
					json += ',';
				}
				json += "{\"id\":" + id + ",\"label\":\"Option " + id +
				        "\",\"enabled\":" + (reply.enabled ? "true" : "false") + "}";
			}
			return json + "]}";
		}
	};
}
