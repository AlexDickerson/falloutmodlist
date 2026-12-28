#pragma once

#include <algorithm>
#include <charconv>
#include <cstdint>
#include <optional>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

// What an !item, !render or !roll line asks for. No game dependency.
//
//   mwiim4.esp 000001 | mwiim4.esp 000210 | views=side,front
//
// Fields are separated by "|", which no file name can hold. The first is the item, or model=<path>.
namespace Order
{
	struct Form
	{
		std::string   plugin;
		std::uint32_t id{ 0 };

		bool operator==(const Form&) const = default;
	};

	// Where the picture is taken from. The barrel of a gun points along +Y and up is +Z.
	struct View
	{
		std::string_view name;
		float            around;  // degrees around the upright axis: 0 is the gun's right side, 90 its muzzle
		float            above;   // degrees up
	};

	inline constexpr View VIEWS[]{
		{ "side", 0.0f, 0.0f },
		{ "left", 180.0f, 0.0f },
		{ "front", 90.0f, 0.0f },
		{ "back", 270.0f, 0.0f },
		{ "top", 0.0f, 90.0f },
		{ "bottom", 0.0f, -90.0f },
		{ "angle", 40.0f, 25.0f },
	};

	struct Request
	{
		Form              item;
		std::string       model;  // a model file instead of an item
		std::vector<Form> parts;
		bool              bare{ false };  // starts without the parts the item comes with
		bool              worn{ false };  // on a body, together with the armor among the parts
		bool              female{ false };
		std::vector<View> views;
		std::uint32_t     width{ 1280 };
		float             scale{ 0.0f };  // pixels per game unit, 0 to fill the width
		std::uint32_t     count{ 100 };
		std::uint32_t     level{ 1 };
		std::uint32_t     pause{ 0 };  // milliseconds after each step of !render, to look for its faults from outside
		std::string       name;
	};

	inline std::string_view Trim(std::string_view a_text)
	{
		const auto first = a_text.find_first_not_of(" \t");
		return first == a_text.npos ? std::string_view{} : a_text.substr(first, a_text.find_last_not_of(" \t") - first + 1);
	}

	template <class T>
	bool Number(std::string_view a_text, T& a_out, T a_min, T a_max)
	{
		T          value{};
		const auto end = a_text.data() + a_text.size();
		const auto result = std::from_chars(a_text.data(), end, value);
		if (a_text.empty() || result.ec != std::errc{} || result.ptr != end || !(value >= a_min && value <= a_max)) {
			return false;
		}
		a_out = value;
		return true;
	}

	// "My Mod.esp 000800"
	inline std::optional<Form> ParseForm(std::string_view a_text)
	{
		const auto space = a_text.rfind(' ');
		if (space == a_text.npos) {
			return std::nullopt;
		}
		const auto number = a_text.substr(space + 1);
		Form       form{ std::string(Trim(a_text.substr(0, space))) };
		const auto end = number.data() + number.size();
		const auto result = std::from_chars(number.data(), end, form.id, 16);
		if (form.plugin.empty() || number.empty() || result.ec != std::errc{} || result.ptr != end || form.id == 0) {
			return std::nullopt;
		}
		return form;
	}

	// "mwiim4.esp 000001 x3": what !give puts into the player's inventory.
	struct Gift
	{
		Form          form;
		std::uint32_t count{ 1 };
	};

	inline std::pair<std::vector<Gift>, std::string> ParseGifts(std::string_view a_text)
	{
		std::vector<Gift> out;
		while (true) {
			const auto bar = a_text.find('|');
			const auto field = Trim(a_text.substr(0, bar));
			auto       name = field;
			Gift       gift;
			// The count is the last word, if it starts with x. A form number never does.
			if (const auto space = field.rfind(' '); space != field.npos && field.substr(space + 1).starts_with('x')) {
				if (!Number(field.substr(space + 2), gift.count, 1u, 100000u)) {
					return { {}, "\"" + std::string(field) + "\": the count must be from x1 to x100000" };
				}
				name = Trim(field.substr(0, space));
			}
			const auto form = ParseForm(name);
			if (!form) {
				return { {}, "\"" + std::string(field) + "\": each entry is a plugin, a form number and maybe a count, such as mwiim4.esp 000001 x2" };
			}
			gift.form = *form;
			out.push_back(std::move(gift));
			if (bar == a_text.npos) {
				return { std::move(out), {} };
			}
			a_text.remove_prefix(bar + 1);
		}
	}

	// The request, or why it can't be used.
	inline std::pair<Request, std::string> Parse(std::string_view a_text)
	{
		Request     out;
		std::string error;
		bool        first = true;
		while (error.empty()) {
			const auto bar = a_text.find('|');
			const auto field = Trim(a_text.substr(0, bar));
			const auto value = [&](std::string_view a_key) -> std::optional<std::string_view> {
				return field.starts_with(a_key) ? std::optional{ field.substr(a_key.size()) } : std::nullopt;
			};
			const auto bad = [&](std::string_view a_wanted) { error = "\"" + std::string(field) + "\": " + std::string(a_wanted); };

			if (const auto model = value("model="); model && first) {
				out.model = *model;
				if (out.model.empty()) {
					bad("name a model file");
				}
			} else if (first) {
				if (const auto form = ParseForm(field)) {
					out.item = *form;
				} else {
					bad("the first field must be a plugin and a form number, such as mwiim4.esp 000001");
				}
			} else if (field == "bare") {
				out.bare = true;
			} else if (field == "worn") {
				out.worn = true;
			} else if (field == "female") {
				out.female = true;
			} else if (const auto views = value("views=")) {
				for (auto rest = *views; error.empty() && !rest.empty();) {
					const auto comma = rest.find(',');
					const auto name = Trim(rest.substr(0, comma));
					const auto found = std::ranges::find(VIEWS, name, &View::name);
					if (found == std::end(VIEWS)) {
						bad("views are side, left, front, back, top, bottom and angle");
					} else {
						out.views.push_back(*found);
					}
					rest = comma == rest.npos ? std::string_view{} : rest.substr(comma + 1);
				}
				if (error.empty() && (out.views.empty() || out.views.size() > 8)) {
					bad("name one to eight views");
				}
			} else if (const auto width = value("width=")) {
				if (!Number(*width, out.width, 64u, 4096u)) {
					bad("the width must be from 64 to 4096");
				}
			} else if (const auto scale = value("scale=")) {
				if (!Number(*scale, out.scale, 0.01f, 1000.0f)) {
					bad("the scale must be from 0.01 to 1000 pixels per unit");
				}
			} else if (const auto count = value("count=")) {
				if (!Number(*count, out.count, 1u, 10000u)) {
					bad("the count must be from 1 to 10000");
				}
			} else if (const auto level = value("level=")) {
				if (!Number(*level, out.level, 1u, 1000u)) {
					bad("the level must be from 1 to 1000");
				}
			} else if (const auto pause = value("pause=")) {
				if (!Number(*pause, out.pause, 1u, 60000u)) {
					bad("the pause must be from 1 to 60000 milliseconds");
				}
			} else if (const auto name = value("as=")) {
				out.name = *name;
				const auto plain = [](char a_char) {
					return (a_char >= '0' && a_char <= '9') || (a_char >= 'a' && a_char <= 'z') || (a_char >= 'A' && a_char <= 'Z') || a_char == '-' || a_char == '_';
				};
				if (out.name.empty() || out.name.size() > 100 || !std::ranges::all_of(out.name, plain)) {
					bad("a name has letters, digits, - and _");
				}
			} else if (const auto part = ParseForm(field)) {
				out.parts.push_back(*part);
			} else {
				bad("neither an option nor a plugin and a form number");
			}

			first = false;
			if (bar == a_text.npos) {
				break;
			}
			a_text.remove_prefix(bar + 1);
		}
		return { std::move(out), std::move(error) };
	}
}
