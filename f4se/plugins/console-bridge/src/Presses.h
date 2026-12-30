#pragma once

#include <algorithm>
#include <charconv>
#include <cmath>
#include <optional>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

// Which buttons a test holds down, and what the game should hear about them each frame. No game dependency.
namespace Presses
{
	// "Sprint" is a control and stands for the key it is on. "78" is a key by its number. "13:Accept" is a key with the
	// name that a menu knows it by.
	struct Button
	{
		std::string control;
		int         key{ -1 };

		bool operator==(const Button&) const = default;
	};

	struct Order
	{
		std::vector<Button> buttons;
		double              seconds{ 0.1 };
	};

	inline std::optional<Button> ParseButton(std::string_view a_text)
	{
		Button     button;
		const auto colon = a_text.find(':');
		const auto number = a_text.substr(0, colon);
		const auto end = number.data() + number.size();
		if (!number.empty() && std::from_chars(number.data(), end, button.key).ptr == end) {
			button.control = colon == a_text.npos ? "" : a_text.substr(colon + 1);
			return button;
		}
		button.key = -1;
		if (colon != a_text.npos || a_text.empty()) {
			return std::nullopt;
		}
		button.control = a_text;
		return button;
	}

	// "Forward+Sprint 3": buttons held together, then for how many seconds.
	inline std::optional<Order> Parse(std::string_view a_text)
	{
		Order      order;
		const auto space = a_text.find(' ');
		auto       names = a_text.substr(0, space);
		if (space != a_text.npos) {
			const auto rest = a_text.substr(space + 1);
			const auto end = rest.data() + rest.size();
			if (rest.empty() || std::from_chars(rest.data(), end, order.seconds).ptr != end || !(order.seconds > 0.0) || order.seconds > 60.0) {
				return std::nullopt;
			}
		}
		while (true) {
			const auto plus = names.find('+');
			const auto button = ParseButton(names.substr(0, plus));
			if (!button) {
				return std::nullopt;
			}
			order.buttons.push_back(*button);
			if (plus == names.npos) {
				return order;
			}
			names.remove_prefix(plus + 1);
		}
	}

	struct Event
	{
		Button button;
		float  value{ 0.0f };  // 1 while down, 0 when let go
		float  held{ 0.0f };   // seconds, 0 in the first frame
	};

	// One per receiver, because each gets every event of a frame.
	class Schedule
	{
	public:
		// Each button goes down a little after the one before: sprinting needs the player to be moving already.
		static constexpr double GAP{ 0.2 };

		void Add(const Order& a_order, double a_now)
		{
			auto start = a_now;
			for (const auto& button : a_order.buttons) {
				waiting.push_back({ button, start, a_now + a_order.seconds + GAP * static_cast<double>(a_order.buttons.size() - 1) });
				start += GAP;
			}
		}

		std::vector<Event> Frame(double a_now)
		{
			std::vector<Event> events;
			std::erase_if(waiting, [&](Entry& a_entry) {
				if (a_now < a_entry.start) {
					return false;
				}
				if (!a_entry.down) {
					// Even a press shorter than a frame has to be seen going down.
					a_entry.down = a_now;
					events.push_back({ a_entry.button, 1.0f, 0.0f });
					return false;
				}
				const auto held = std::max(static_cast<float>(a_now - *a_entry.down), 0.001f);
				const bool over = a_now >= a_entry.end;
				events.push_back({ a_entry.button, over ? 0.0f : 1.0f, held });
				return over;
			});
			return events;
		}

		bool Idle() const { return waiting.empty(); }

	private:
		struct Entry
		{
			Button                button;
			double                start;
			double                end;
			std::optional<double> down{};
		};
		std::vector<Entry> waiting;
	};

	// "600 -100 0.5": counts of a mouse to the right and down in each second, then for how many seconds.
	struct Turn
	{
		double right{ 0.0 };
		double down{ 0.0 };
		double seconds{ 0.0 };
	};

	inline std::optional<Turn> ParseTurn(std::string_view a_text)
	{
		Turn turn;
		for (const auto number : { &turn.right, &turn.down, &turn.seconds }) {
			const auto space = a_text.find(' ');
			const auto word = a_text.substr(0, space);
			const auto end = word.data() + word.size();
			if (word.empty() || std::from_chars(word.data(), end, *number).ptr != end || !(std::abs(*number) <= 100000.0)) {
				return std::nullopt;
			}
			a_text.remove_prefix(space == a_text.npos ? a_text.size() : space + 1);
		}
		return a_text.empty() && turn.seconds > 0.0 && turn.seconds <= 60.0 ? std::optional{ turn } : std::nullopt;
	}

	struct Moved
	{
		int right{ 0 };
		int down{ 0 };
	};

	// Whole counts for each frame. What is left over goes to the next one, so the whole turn is the same at any frame rate.
	class Mouse
	{
	public:
		void Add(const Turn& a_turn, double a_now)
		{
			turn = a_turn;
			start = a_now;
			sent = {};
		}

		Moved Frame(double a_now)
		{
			if (!turn) {
				return {};
			}
			const double part = std::clamp(a_now - start, 0.0, turn->seconds);
			const Moved  whole{ static_cast<int>(turn->right * part), static_cast<int>(turn->down * part) };
			const Moved  now{ whole.right - sent.right, whole.down - sent.down };
			sent = whole;
			if (part >= turn->seconds) {
				turn.reset();
			}
			return now;
		}

	private:
		std::optional<Turn> turn;
		double              start{ 0.0 };
		Moved               sent;
	};
}
