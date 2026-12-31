#pragma once

#include "Draw.h"
#include "Log.h"
#include "Meters.h"

namespace Draw
{
	// The game's messages, such as picked up items. The game shows a few at a time and makes the rest wait. This takes
	// each one as it arrives, so none waits, and draws the list itself. Use it after the menu has advanced.
	class Messages
	{
	public:
		// False if it can't be shown, so that it isn't tried again on this HUD.
		bool Update(RE::HUDMenu& a_menu, float a_seconds, bool a_on)
		{
			Value clip;
			Value parent;
			Value arriving;
			if (!a_menu.uiMovie || !a_menu.uiMovie->GetVariable(&clip, "root.HUDNotificationsGroup_mc.Messages_mc") || !clip.IsObject() ||
				!Child(clip, "parent", parent) || !Child(clip, "MessageArray", arriving)) {
				REX::ERROR("the HUD has no message list as expected, so it keeps its look");
				return false;
			}
			if (Value first; !Child(clip, NAMES[0], first)) {
				if (!Add(a_menu, parent, clip)) {
					REX::ERROR("could not draw the messages, so they keep their look");
					return false;
				}
				lines = {};
				drawn = false;
				REX::INFO("messages have our look");
			}
			const auto* const part = Find(a_menu, RE::VTABLE::HUDMessages[0]);
			const bool        room = !part || part->hudModes.canBeVisible;
			if (room) {
				lines.Pass(a_seconds);  // a message that arrives in a menu is still there after it
			}

			// Oldest first: what the game already shows, what HUDFramework or FallUI has put aside, what has just come.
			TakeShown(clip);
			Value waiting;
			if (Child(clip, "StoredMessageArray", waiting)) {
				TakeQueue(waiting);
			}
			TakeQueue(arriving);

			std::vector<std::pair<std::string, double>> look;
			if (room && a_on) {
				for (const auto& line : lines.All()) {
					look.emplace_back(line.Shown(), line.Opacity());
				}
			}
			if (!drawn || look != shown) {
				if (!Draw(clip, parent, look)) {
					REX::ERROR("could not draw the messages");
					return false;
				}
				drawn = true;
				shown = std::move(look);
			}
			if (const auto* const counter = Find(a_menu, RE::VTABLE::HUDAmmoCounter[0]); counter && green) {
				green->shaderFX = counter->shaderFX;
			}
			return true;
		}

	private:
		static constexpr std::array<const char*, 2> NAMES{ "ironManMessagesGreen", "ironManMessagesWhite" };

		static constexpr double SIZE{ 15.0 };
		static constexpr double ROW{ 18.0 };
		static constexpr double PADDING{ 3.0 };
		static constexpr double GAP{ 5.0 };
		static constexpr double BAR{ 2.0 };
		static constexpr double INSET{ 12.0 };

		bool Add(RE::HUDMenu& a_menu, Value& a_parent, Value& a_clip)
		{
			std::array<Value, 2> sprites;
			for (std::size_t i = 0; i < NAMES.size(); ++i) {
				if (!AddSprite(*a_menu.uiMovie, a_parent, a_clip, NAMES[i], sprites[i])) {
					return false;
				}
			}
			green = AddPart(a_menu, sprites[0], 18, 255, 21);
			AddPart(a_menu, sprites[1], 242, 242, 238);
			return true;
		}

		void Take(const Value& a_message)
		{
			Value text;
			if (a_message.GetMember("messageText", &text) && text.IsString()) {
				if (logged < 40) {
					++logged;
					REX::INFO("message: {}", text.GetString());
				}
				lines.Add(text.GetString());
			}
		}

		// HUDFramework sends commands to its widgets as messages that start with "|". Those stay, in their order.
		void TakeQueue(Value& a_queue)
		{
			const int count = static_cast<int>(Number(a_queue, "length", 0.0));
			for (int i = 0; i < count; ++i) {
				Value message;
				Value text;
				if (!a_queue.Invoke("shift", &message) || !message.IsObject()) {
					return;
				}
				if (message.GetMember("messageText", &text) && text.IsString() && text.GetString()[0] == '|') {
					a_queue.Invoke("push", nullptr, std::array<Value, 1>{ message });
				} else {
					Take(message);
				}
			}
		}

		// The list takes a new message off the queue itself before we get to it. We take it out of the list again:
		// hiding it was not enough, because the game shades the area behind whatever the list holds.
		// HUDFramework and FallUI keep a second queue. The list of the game's own interface file has none, and it
		// takes no further message if one disappears while it thinks that it is still moving. So that list lets go
		// of its last message itself: once the message has started to fade in, UpdatePositions ends the move and
		// RemoveMessages(false) takes the message out.
		void TakeShown(Value& a_clip)
		{
			Value      showing;
			Value      second;
			const bool stored = Child(a_clip, "StoredMessageArray", second);
			if (Child(a_clip, "ShownMessageArray", showing)) {
				const int count = static_cast<int>(Number(showing, "length", 0.0));
				for (int left = count; left > 0; --left) {
					Value item;
					Value data;
					if (!showing.Invoke("shift", &item) || !item.IsObject()) {
						break;
					}
					if (Child(item, "data", data)) {
						Take(data);
					}
					if (!stored && left == 1) {
						showing.Invoke("push", nullptr, std::array<Value, 1>{ item });
						item.Invoke("FadeIn");
						a_clip.Invoke("UpdatePositions");
						a_clip.Invoke("RemoveMessages", std::array<Value, 1>{ Value(false) });
					} else {
						a_clip.Invoke("removeChild", std::array<Value, 1>{ item });
					}
				}
				if (stored && count > 0) {
					// With nothing left in it, FallUI's list is ready for the next one only after this.
					a_clip.Invoke("RemoveMessages", std::array<Value, 1>{ Value(true) });
				}
			}
			// What is left, such as FallUI's brackets, is hidden one by one: the game shows the list itself again
			// when a message comes.
			const int count = static_cast<int>(Number(a_clip, "numChildren", 0.0));
			for (int i = 0; i < count; ++i) {
				Value child;
				if (a_clip.Invoke("getChildAt", &child, std::array<Value, 1>{ Value(i) }) && child.IsObject()) {
					child.SetMember("alpha", 0.0);
				}
			}
		}

		static bool Draw(const Value& a_clip, const Value& a_parent, const std::vector<std::pair<std::string, double>>& a_lines)
		{
			std::array<Value, 2> graphics;
			for (std::size_t i = 0; i < NAMES.size(); ++i) {
				Value sprite;
				if (!Child(a_clip, NAMES[i], sprite) || !Child(sprite, "graphics", graphics[i])) {
					return false;
				}
				for (const auto* member : { "x", "y" }) {
					if (Value value; a_clip.GetMember(member, &value)) {
						sprite.SetMember(member, value);
					}
				}
				graphics[i].Invoke("clear");
			}
			double top = 0.0;
			for (const auto& [text, alpha] : a_lines) {
				const auto   rows = Log::Rows(text);
				const double height = ROW * static_cast<double>(rows.size()) + 2.0 * PADDING;
				double       width = 0.0;
				for (const auto& row : rows) {
					width = std::max(width, Text::Width(row, SIZE));
				}
				Fill(graphics[0], Meters::Box(0.0, top, width + 2.0 * INSET, top + height), 0x000000u, 0.0, 0.62 * alpha);
				Fill(graphics[0], Meters::Box(0.0, top, BAR, top + height), 0xFFFFFFu, 0.0, alpha);
				for (std::size_t i = 0; i < rows.size(); ++i) {
					const double middle = top + PADDING + ROW * (static_cast<double>(i) + 0.5);
					DrawWhite(graphics[1], Text::Outline(rows[i], SIZE, INSET, middle + Middle(SIZE)), alpha);
				}
				top += height + GAP;
			}
			return true;
		}

		RE::BSGFxShaderFXTarget*                    green{ nullptr };  // of the current HUD
		Log::Lines                                  lines;
		std::vector<std::pair<std::string, double>> shown;
		int                                         logged{ 0 };
		bool                                        drawn{ false };
	};
}
