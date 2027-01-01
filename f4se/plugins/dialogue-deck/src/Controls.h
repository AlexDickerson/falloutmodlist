#pragma once

#include <chrono>
#include <string_view>
#include <utility>
#include <vector>

namespace Deck
{
	// Borrow the game's events for one PlayerControls call. Do not toggle
	// global control flags or undo any restrictions imposed by another menu.
	inline bool Movement(int key, std::string_view action)
	{
		return key == 'W' || key == 'A' || key == 'S' || key == 'D' ||
		       action == "Forward" || action == "Back" || action == "Strafe Left" ||
		       action == "Strafe Right" || action == "StrafeLeft" || action == "StrafeRight";
	}

	struct NeutralMovement
	{
		std::vector<std::pair<float*, float>> saved;

		void Hold(float& value)
		{
			if (value > 0.0F) {
				saved.emplace_back(&value, value);
				value = 0.0F;
			}
		}

		~NeutralMovement()
		{
			for (const auto& [value, before] : saved) {
				*value = before;
			}
		}
	};

	struct Keys
	{
		int seven{ 219 };     // [
		int fourteen{ 221 };  // ]

		int Size(int key) const
		{
			if (key <= 0 || key > 255 || key == 27 || (key >= 112 && key <= 115) ||
				key == 118 || key == 119 || seven == fourteen) {
				return 0;
			}
			return key == seven ? 7 : key == fourteen ? 14 : 0;
		}
	};

	// Passive HUD layers and the provider's own input layer can coexist with Deck.
	inline bool Competes(std::string_view name)
	{
		return !name.empty() && name != "HUDMenu" && name != "ButtonBarMenu" &&
		       name != "CursorMenu" && name != "DearModdingUI_Frame" &&
		       name != "SubtitleMenu" && !name.starts_with("PrismaUI");
	}

	// Only a trial started over an existing prompt can bypass its two menu guards.
	struct Diagnostic
	{
		bool enabled{};
		unsigned setting{}, next{}, mode{};
		bool active{};

		bool Allow(bool dialogue, bool driver) const
		{
			return enabled && setting <= 3 && dialogue && !driver;
		}

		void Begin()
		{
			active = true;
			mode = setting == 3 ? next : setting;
			next = (mode + 1) % 3;
		}

		const char* Name() const
		{
			return mode == 2 ? "FocusOverlay" : mode == 1 ? "disableFocusMenu" : "normal";
		}
	};

	inline bool Blocks(std::string_view name, bool testing)
	{
		return Competes(name) && !(testing && name == "DialogueMenu");
	}

	struct Focus
	{
		bool observed{};

		bool Lost(bool owns, std::chrono::steady_clock::duration elapsed)
		{
			observed |= owns;
			return !owns && (observed || elapsed > std::chrono::seconds(1));
		}
	};

	struct Context
	{
		bool dead{}, dialogue{}, menu{}, invalid{}, timedOut{}, lostFocus{};

		std::string_view Reason() const
		{
			if (dead) return "death";
			if (dialogue) return "dialogue";
			if (menu) return "menu";
			if (invalid) return "unavailable";
			if (timedOut) return "page timeout";
			if (lostFocus) return "lost keyboard";
			return {};
		}
	};

	// The page can see Escape before MenuControls. Keep its matching release
	// even if the JS callback already closed the view. Never eat the next press.
	struct Escape
	{
		using Clock = std::chrono::steady_clock;
		bool down{};
		bool fromPage{};
		Clock::time_point sent{};

		void Page(Clock::time_point now)
		{
			if (!down) {
				fromPage = true;
				sent = now;
			}
		}

		bool Filter(bool first, bool pressed, bool active, Clock::time_point now)
		{
			if (first) {
				down = active || (fromPage && now - sent < std::chrono::milliseconds(400));
				fromPage = false;
				return false;
			}
			const bool ours = down || fromPage || active;
			if (!pressed) {
				down = fromPage = false;
			}
			return ours;
		}
	};

	// Detach only withheld events for this receiver. Restore the input chain
	// before it reaches the next receiver, including adjacent withheld events.
	template <class Input, class Filter, class Forward>
	void ForwardInput(Input* first, Filter omit, Forward forward)
	{
		std::vector<std::pair<Input*, Input*>> changed;
		Input* last = nullptr;
		for (auto* item = first; item; item = item->next) {
			if (!omit(*item)) {
				last = item;
			} else if (last) {
				if (changed.empty() || changed.back().first != last) {
					changed.emplace_back(last, last->next);
				}
				last->next = item->next;
			} else {
				first = item->next;
			}
		}
		forward(first);
		for (const auto& [item, next] : changed) {
			item->next = next;
		}
	}
}
