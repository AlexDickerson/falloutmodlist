#pragma once

#include "Draw.h"
#include "Loot.h"
#include "Meters.h"

#include <algorithm>
#include <string>
#include <vector>

namespace Draw
{
	// The activation prompt and quick loot. The game keeps filling in its own, which this hides and draws again where
	// the game has them. Green parts take the color of the game's, so they turn red on what belongs to somebody.
	class Prompts
	{
	public:
		// False if it can't be shown, so that it isn't tried again on this HUD.
		bool Update(RE::HUDMenu& a_menu)
		{
			Value prompt;
			Value list;
			if (!a_menu.uiMovie || !a_menu.uiMovie->GetVariable(&prompt, "root.CenterGroup_mc.RolloverWidget_mc") || !prompt.IsObject() ||
				!a_menu.uiMovie->GetVariable(&list, "root.CenterGroup_mc.QuickContainerWidget_mc") || !list.IsObject()) {
				REX::ERROR("the HUD has no activation prompt and quick loot as expected, so they keep their look");
				return false;
			}
			return Show(a_menu, prompt, RE::VTABLE::HUDRollover[0], promptPart, [&] { return ReadPrompt(prompt); }) &&
			       Show(a_menu, list, RE::VTABLE::HUDQuickContainer[0], listPart, [&] { return ReadList(list); });
		}

	private:
		struct Button
		{
			std::string key;
			std::string verb;
			bool        operator==(const Button&) const = default;
		};

		struct Row
		{
			Loot::Item item;
			double     order{ 0.0 };
			bool       selected{ false };
			bool       legendary{ false };
			bool       favorite{ false };
			bool       searched{ false };
			bool       better{ false };
			bool       operator==(const Row& a_other) const
			{
				return item.name == a_other.item.name && item.count == a_other.item.count && selected == a_other.selected &&
				       legendary == a_other.legendary && favorite == a_other.favorite && searched == a_other.searched && better == a_other.better;
			}
		};

		struct Content
		{
			std::string         title;  // of the container, or the name in the prompt
			std::vector<Row>    rows;
			std::vector<Button> buttons;
			double              left{ 0.0 };  // of the list, from the widget's own position
			double              top{ 0.0 };
			bool                list{ false };
			bool                operator==(const Content&) const = default;
		};

		struct Part
		{
			std::array<const char*, 2> names;
			RE::BSGFxShaderFXTarget*   green{ nullptr };  // of the current HUD
			Content                    shown;
			bool                       drawn{ false };
			std::vector<std::string>   logged{};
		};

		static constexpr double SIZE{ 15.0 };
		static constexpr double SMALL{ 13.0 };
		static constexpr double LARGE{ 17.0 };
		static constexpr double ROW{ 22.0 };
		static constexpr double WIDE{ 262.0 };
		static constexpr double LINE{ 1.5 };
		static constexpr double WIDEST{ 400.0 };

		// The game turns what belongs to somebody red by giving a target in the part its warning color.
		static const RE::BSGFxShaderFXTarget* Warning(const RE::BSGFxShaderFXTarget& a_target)
		{
			if (a_target.HUDColorType.get() == RE::HUDColorTypes::kWarningColor) {
				return &a_target;
			}
			for (const auto* const child : a_target.shaderFXObjects) {
				if (child) {
					if (const auto* const warning = Warning(*child)) {
						return warning;
					}
				}
			}
			return nullptr;
		}

		// Which colors the game has set on a part, each new combination once, to find what the red hangs on.
		static void Describe(const RE::BSGFxShaderFXTarget& a_target, std::string& a_text)
		{
			a_text += std::to_string(static_cast<std::uint32_t>(a_target.HUDColorType.get()));
			a_text += " flags " + std::to_string(static_cast<std::uint32_t>(a_target.shaderFX.enabledStates.get())) + " rgb";
			const auto& color = a_target.shaderFX.colorMultipliers;
			a_text += " " + std::to_string(static_cast<int>(color.r * 100)) + "/" + std::to_string(static_cast<int>(color.g * 100)) + "/" + std::to_string(static_cast<int>(color.b * 100));
			for (const auto* const child : a_target.shaderFXObjects) {
				if (child) {
					a_text += " [";
					Describe(*child, a_text);
					a_text += "]";
				}
			}
		}

		static bool Shown(const Value& a_clip) { return a_clip.IsObject() && Visible(a_clip); }

		static bool ShownChild(const Value& a_clip, const char* a_name)
		{
			Value child;
			return Child(a_clip, a_name, child) && Visible(child);
		}

		static std::vector<Value> Children(Value& a_clip)
		{
			std::vector<Value> children;
			const int          count = static_cast<int>(Number(a_clip, "numChildren", 0.0));
			for (int i = 0; i < count; ++i) {
				Value child;
				if (a_clip.Invoke("getChildAt", &child, std::array<Value, 1>{ Value(i) }) && child.IsObject()) {
					children.push_back(child);
				}
			}
			return children;
		}

		// The bar holds a clip that holds one clip for each button.
		static std::vector<Button> Buttons(const Value& a_widget)
		{
			std::vector<Button> buttons;
			Value               bar;
			if (!Child(a_widget, "ButtonHintBar_mc", bar) || !Visible(bar)) {
				return buttons;
			}
			for (auto& holder : Children(bar)) {
				if (!Visible(holder)) {
					continue;
				}
				for (auto& button : Children(holder)) {
					Value verb;
					Value icons;
					Value icon;
					Value key;
					if (!Visible(button) || !Child(button, "textField_tf", verb)) {
						continue;
					}
					Button read;
					read.verb = Loot::Verb(Words(verb));
					if (Child(button, "IconHolderInstance", icons) && Child(icons, "IconAnimInstance", icon) && Child(icon, "Icon_tf", key)) {
						read.key = Loot::Key(Words(key));
					}
					if (!read.verb.empty()) {
						buttons.push_back(std::move(read));
					}
				}
			}
			return buttons;
		}

		static Content ReadPrompt(Value& a_widget)
		{
			Content content;
			Value   name;
			if (Child(a_widget, "RolloverName_tf", name) && Visible(name)) {
				content.title = Log::Untagged(Words(name));
			}
			content.buttons = Buttons(a_widget);
			if (!content.title.empty()) {
				Row marks;
				marks.legendary = ShownChild(a_widget, "LegendaryIcon_mc");
				marks.searched = ShownChild(a_widget, "TaggedForSearchIcon_mc");
				content.rows.push_back(marks);
			}
			return content;
		}

		static Content ReadList(Value& a_widget)
		{
			Content content;
			content.list = true;
			Value header;
			Value holder;
			Value title;
			Value items;
			if (!Child(a_widget, "ListItems_mc", items)) {
				return content;
			}
			if (Child(a_widget, "ListHeaderAndBracket_mc", header) && Child(header, "ContainerName_mc", holder) && Child(holder, "textField_tf", title)) {
				content.title = Log::Plain(Words(title));
			}
			content.left = Number(items, "x", -135.0);
			const double y = Number(items, "y", 0.0);
			for (const auto* id : { "ItemText0", "ItemText1", "ItemText2", "ItemText3", "ItemText4" }) {
				Value item;
				Value name;
				Value selection;
				if (!Child(items, id, item) || !Visible(item) || !Child(item, "ItemName_tf", name)) {
					continue;
				}
				Row row;
				row.item = Loot::Split(Words(name));
				row.order = Number(item, "y", 0.0);
				// The game shows the selection by this clip's alpha, so only its visibility is ours to change.
				row.selected = Child(item, "SelectionIndicator_mc", selection) && Number(selection, "alpha", 0.0) > 0.5;
				row.legendary = ShownChild(item, "LegendaryIcon_mc");
				row.favorite = ShownChild(item, "FavoriteIcon_mc");
				row.searched = ShownChild(item, "TaggedForSearchIcon_mc");
				row.better = ShownChild(item, "BetterIcon_mc");
				content.rows.push_back(std::move(row));
			}
			std::sort(content.rows.begin(), content.rows.end(), [](const Row& a_one, const Row& a_two) { return a_one.order < a_two.order; });
			if (!content.rows.empty()) {
				content.top = y + content.rows.front().order;
			}
			content.buttons = Buttons(a_widget);
			return content;
		}

		template <class Read>
		bool Show(RE::HUDMenu& a_menu, Value& a_widget, REL::ID a_vtable, Part& a_part, Read a_read)
		{
			Value parent;
			if (!Child(a_widget, "parent", parent)) {
				return false;
			}
			if (Value first; !Child(a_widget, a_part.names[0], first)) {
				std::array<Value, 2> sprites;
				for (std::size_t i = 0; i < sprites.size(); ++i) {
					if (!AddSprite(*a_menu.uiMovie, parent, a_widget, a_part.names[i], sprites[i])) {
						REX::ERROR("could not draw the activation prompt and quick loot, so they keep their look");
						return false;
					}
				}
				a_part.green = AddPart(a_menu, sprites[0], 18, 255, 21);
				AddPart(a_menu, sprites[1], 242, 242, 238);
				a_part.drawn = false;
			}
			// The widget's own clips stay as they are, so what they say and whether they show can still be read. They are
			// also shrunk to nothing: FallUI fades its list while it scrolls, which brought back a shadow of it.
			for (auto& child : Children(a_widget)) {
				child.SetMember("alpha", 0.0);
				child.SetMember("scaleX", 0.0);
				child.SetMember("scaleY", 0.0);
			}

			const auto* const part = Find(a_menu, a_vtable);
			const bool        room = !part || part->hudModes.canBeVisible;
			const double      alpha = room && Shown(a_widget) ? Number(a_widget, "alpha", 1.0) : 0.0;
			std::array<Value, 2> sprites;
			for (std::size_t i = 0; i < sprites.size(); ++i) {
				if (!Child(a_widget, a_part.names[i], sprites[i])) {
					return false;
				}
				for (const auto* member : { "x", "y", "scaleX", "scaleY" }) {
					if (Value value; a_widget.GetMember(member, &value)) {
						sprites[i].SetMember(member, value);
					}
				}
				sprites[i].SetMember("alpha", alpha);
				sprites[i].SetMember("visible", alpha > 0.0);
			}
			if (part && a_part.green) {
				const auto* const warning = Warning(*part);
				// Only the color: the game's part can carry a background box of its own, which would come with the rest.
				const auto& source = warning ? warning->shaderFX : part->shaderFX;
				a_part.green->shaderFX.colorMultipliers = source.colorMultipliers;
				a_part.green->shaderFX.colorBrightness = source.colorBrightness;
				std::string colors;
				Describe(*part, colors);
				if (std::ranges::find(a_part.logged, colors) == a_part.logged.end() && a_part.logged.size() < 12) {
					REX::INFO("{}: colors {}", a_part.names[0], colors);
					a_part.logged.push_back(colors);
				}
			}
			if (alpha <= 0.0) {
				return true;
			}
			auto content = a_read();
			if (a_part.drawn && content == a_part.shown) {
				return true;
			}
			std::array<Value, 2> graphics;
			for (std::size_t i = 0; i < sprites.size(); ++i) {
				if (!Child(sprites[i], "graphics", graphics[i])) {
					return false;
				}
				graphics[i].Invoke("clear");
			}
			if (content.list) {
				DrawList(graphics[0], graphics[1], content);
			} else {
				DrawPrompt(graphics[0], graphics[1], content);
			}
			a_part.drawn = true;
			a_part.shown = std::move(content);
			return true;
		}

		static void Area(Value& a_graphics, double a_left, double a_top, double a_right, double a_bottom, std::uint32_t a_color = 0xFFFFFFu, double a_alpha = 1.0)
		{
			Fill(a_graphics, Meters::Box(a_left, a_top, a_right, a_bottom), a_color, 0.0, a_alpha);
		}

		static double ButtonWidth(const Button& a_button)
		{
			const double key = a_button.key.empty() ? 0.0 : Text::Width(a_button.key + " ", SMALL);
			return key + Text::Width(a_button.verb, SMALL) + 22.0;
		}

		// "[E TAKE]": the key in grey, the verb and brackets in the HUD's color.
		static void DrawButton(Value& a_green, Value& a_white, const Button& a_button, double a_left, double a_top)
		{
			const double right = a_left + ButtonWidth(a_button);
			const double bottom = a_top + 20.0;
			const double baseline = a_top + 10.0 + Middle(SMALL);
			Area(a_green, a_left, a_top, right, bottom, 0x000000u, 0.55);
			for (const double edge : { a_left, right - LINE }) {
				Area(a_green, edge, a_top, edge + LINE, bottom);
			}
			for (const double end : { a_left, right - 6.0 }) {
				Area(a_green, end, a_top, end + 6.0, a_top + LINE);
				Area(a_green, end, bottom - LINE, end + 6.0, bottom);
			}
			double x = a_left + 11.0;
			if (!a_button.key.empty()) {
				Fill(a_white, Text::Outline(a_button.key, SMALL, x, baseline), 0xFFFFFFu, 0.0, 0.65);
				x += Text::Width(a_button.key + " ", SMALL);
			}
			Fill(a_green, Text::Outline(a_button.verb, SMALL, x, baseline), 0xFFFFFFu);
		}

		// Marks after a name: a star for legendary, a diamond for favorite, a ring for searched for, an arrow for better.
		static void DrawMarks(Value& a_graphics, const Row& a_row, double a_left, double a_middle, std::uint32_t a_color)
		{
			const auto shape = [&](const std::vector<std::array<double, 2>>& a_points) {
				a_graphics.Invoke("beginFill", std::array<Value, 2>{ Value(a_color), Value(1.0) });
				for (std::size_t i = 0; i <= a_points.size(); ++i) {
					const auto& at = a_points[i % a_points.size()];  // back to the start, so the outline is closed
					a_graphics.Invoke(i == 0 ? "moveTo" : "lineTo", std::array<Value, 2>{ Value(a_left + at[0]), Value(a_middle + at[1]) });
				}
				a_graphics.Invoke("endFill");
				a_left += 13.0;
			};
			if (a_row.legendary) {
				shape({ { 5, -6 }, { 6.5, -2 }, { 11, -2 }, { 7.5, 1 }, { 9, 5.5 }, { 5, 3 }, { 1, 5.5 }, { 2.5, 1 }, { -1, -2 }, { 3.5, -2 } });
			}
			if (a_row.favorite) {
				shape({ { 5, -5 }, { 10, 0 }, { 5, 5 }, { 0, 0 } });
			}
			if (a_row.searched) {
				// the hole runs the other way round, so it stays open
				shape({ { 3, -5 }, { 7, -5 }, { 10, -2 }, { 10, 2 }, { 7, 5 }, { 3, 5 }, { 0, 2 }, { 0, -2 }, { 3, -5 }, { 3, -2 }, { 2, -1 }, { 2, 1 }, { 4, 3 }, { 6, 3 }, { 8, 1 }, { 8, -1 }, { 6, -3 }, { 4, -3 }, { 3, -2 } });
			}
			if (a_row.better) {
				shape({ { 5, -5 }, { 10, 1 }, { 7, 1 }, { 7, 5 }, { 3, 5 }, { 3, 1 }, { 0, 1 } });
			}
		}

		static double MarksWidth(const Row& a_row)
		{
			return 13.0 * (a_row.legendary + a_row.favorite + a_row.searched + a_row.better);
		}

		static void DrawPrompt(Value& a_green, Value& a_white, const Content& a_content)
		{
			if (!a_content.title.empty()) {
				const double width = Text::Width(a_content.title, LARGE);
				const double baseline = 12.0;
				DrawWhite(a_white, Text::Outline(a_content.title, LARGE, -width / 2.0, baseline));
				if (!a_content.rows.empty()) {
					DrawMarks(a_green, a_content.rows.front(), width / 2.0 + 7.0, baseline - Middle(LARGE), 0xFFFFFFu);
				}
			}
			double total = -7.0;
			for (const auto& button : a_content.buttons) {
				total += ButtonWidth(button) + 7.0;
			}
			double left = -total / 2.0;
			for (const auto& button : a_content.buttons) {
				DrawButton(a_green, a_white, button, left, 22.0);
				left += ButtonWidth(button) + 7.0;
			}
		}

		static void DrawList(Value& a_green, Value& a_white, const Content& a_content)
		{
			if (a_content.rows.empty()) {
				return;
			}
			// Wide enough for all the buttons under it.
			double buttons = 14.0;
			for (const auto& button : a_content.buttons) {
				buttons += ButtonWidth(button) + 6.0;
			}
			// Long names widen it too, up to a point.
			double longest = 0.0;
			for (const auto& row : a_content.rows) {
				longest = std::max(longest, 24.0 + 14.0 + Text::Width(row.item.name, SIZE) + Text::Width(row.item.count, SIZE) + MarksWidth(row));
			}
			const double wide = std::max({ WIDE, buttons, std::min(longest, WIDEST) });
			const double left = a_content.left + (258.0 - wide) / 2.0;
			const double right = left + wide;
			const double top = a_content.top;
			const double first = top + 12.0;  // clear of the lower half of the title, which sits on the top line
			const double end = first + ROW * static_cast<double>(a_content.rows.size()) + 6.0;
			Area(a_green, left, top, right, end + 36.0, 0x000000u, 0.66);

			// The title sits in the line along the top.
			const auto   title = Loot::Fit(a_content.title, 22);
			const double after = left + 16.0 + Text::Width(title, LARGE) + 7.0;
			Area(a_green, left, top, left + 9.0, top + LINE);
			Area(a_green, left, top, left + LINE, top + 7.0);
			if (after < right) {
				Area(a_green, after, top, right, top + LINE);
			}
			Area(a_green, right - LINE, top, right, top + 7.0);
			Fill(a_green, Text::Outline(title, LARGE, left + 16.0, top + Middle(LARGE)), 0xFFFFFFu);

			double y = first;
			for (const auto& row : a_content.rows) {
				const double middle = y + ROW / 2.0;
				const double baseline = middle + Middle(SIZE);
				const double count = Text::Width(row.item.count, SIZE);
				const double room = wide - 24.0 - count - MarksWidth(row) - 14.0;
				const auto   name = Loot::Fit(row.item.name, static_cast<std::size_t>(std::max(0.0, room / Text::Advance(SIZE))));
				const double marks = left + 12.0 + Text::Width(name, SIZE) + 6.0;
				const auto   steps = Text::Outline(name, SIZE, left + 12.0, baseline);
				const auto   number = Text::Outline(row.item.count, SIZE, right - 12.0 - count, baseline);
				if (row.selected) {
					Area(a_green, left, y, right, y + ROW);
					Fill(a_white, steps, 0x000000u);
					Fill(a_white, number, 0x000000u);
					DrawMarks(a_green, row, marks, middle, 0x000000u);
				} else {
					DrawWhite(a_white, steps);
					DrawWhite(a_white, number);
					DrawMarks(a_green, row, marks, middle, 0xFFFFFFu);
				}
				y += ROW;
			}

			Area(a_green, left, end, right, end + LINE);
			double x = left + 10.0;
			for (const auto& button : a_content.buttons) {
				DrawButton(a_green, a_white, button, x, end + 9.0);
				x += ButtonWidth(button) + 6.0;
			}
		}

		Part promptPart{ { "ironManPromptGreen", "ironManPromptWhite" } };
		Part listPart{ { "ironManLootGreen", "ironManLootWhite" } };
	};
}
