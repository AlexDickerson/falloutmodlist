#pragma once

#include "Draw.h"
#include "Meters.h"

#include <algorithm>
#include <cmath>

namespace Draw
{
	// The ammo counter: the game keeps filling in its text fields, which this hides and draws again. The drawings of
	// Magazines and Select Fire follow the same fields, so moving a field moves those too.
	class Counter
	{
	public:
		// False if it can't be shown, so that it isn't tried again on this HUD.
		bool Update(RE::HUDMenu& a_menu, const std::string& a_ammoName, bool a_name, bool a_magazines)
		{
			auto* const clip = Find(a_menu, RE::VTABLE::HUDAmmoCounter[0]);
			Value       rounds;
			Value       reserve;
			Value       line;
			if (!clip || !clip->IsObject() || !a_menu.uiMovie || !Child(*clip, "ClipCount_tf", rounds) || !Child(*clip, "ReserveCount_tf", reserve)) {
				REX::ERROR("the HUD has no ammo counter as expected, so it keeps its look");
				return false;
			}
			Value drawing;
			if (!Child(*clip, DRAWING, drawing)) {
				if (!Add(a_menu, *clip, drawing)) {
					REX::ERROR("could not draw on the ammo counter, so it keeps its look");
					return false;
				}
				shown = {};
				movedTo = NAN;
				REX::INFO("the ammo counter has our look");
			}

			// A HUD layout can move the field at any time. Anything but our own last value is a new place.
			if (const double x = Number(rounds, "x", 0.0); std::isnan(movedTo) || std::abs(x - movedTo) > 0.06) {
				roundsX = x;
			}

			Look look;
			look.rounds = Text::Count(Words(rounds));
			look.reserve = a_magazines && Visible(reserve) ? Text::Count(Words(reserve)) : "";
			look.name = a_name ? a_ammoName : "";
			look.right = roundsX + FIELD_WIDTH;
			look.roundsY = Number(rounds, "y", 0.0);
			look.reserveX = Number(reserve, "x", 0.0);
			look.reserveY = Number(reserve, "y", 0.0);

			// Select Fire's marks end 5 left of the field and get wider with each mode.
			if (Value selector; Child(*clip, "ironManFireModes", selector) && Visible(selector)) {
				look.selectorWidth = Number(selector, "width", 0.0);
			}

			for (auto* field : { &rounds, &reserve }) {
				field->SetMember("alpha", 0.0);
			}
			if (Child(*clip, "AmmoLineInstance", line)) {
				line.SetMember("alpha", 0.0);
			}

			if (look != shown) {
				shown = look;
				if (!Draw(look, rounds, drawing, *clip)) {
					REX::ERROR("could not draw the ammo counter");
					return false;
				}
			}

			// The name isn't in the clip, so it doesn't follow it by itself.
			if (Value name; Child(*clip, NAME, name)) {
				for (const auto* member : { "x", "y", "scaleX", "scaleY", "alpha", "visible" }) {
					if (Value value; clip->GetMember(member, &value)) {
						name.SetMember(member, value);
					}
				}
			}
			return true;
		}

	private:
		static constexpr const char* DRAWING{ "ironManCounter" };
		static constexpr const char* NAME{ "ironManAmmoName" };

		static constexpr double FIELD_WIDTH{ 50.0 };
		static constexpr double ROUNDS_SIZE{ 44.0 };
		static constexpr double RESERVE_SIZE{ 24.0 };
		static constexpr double NAME_SIZE{ 15.0 };

		struct Look
		{
			std::string rounds;
			std::string reserve;
			std::string name;
			double      right{ 0.0 };
			double      roundsY{ 0.0 };
			double      reserveX{ 0.0 };
			double      reserveY{ 0.0 };
			double      selectorWidth{ 0.0 };

			bool operator==(const Look&) const = default;
		};

		// The name is white, so it is a part of its own next to the counter.
		static bool Add(RE::HUDMenu& a_menu, Value& a_clip, Value& a_drawing)
		{
			if (!AddSprite(*a_menu.uiMovie, a_clip, a_clip, DRAWING, a_drawing)) {
				return false;
			}
			Value parent;
			Value name;
			if (!Child(a_clip, "parent", parent) || !AddSprite(*a_menu.uiMovie, parent, a_clip, NAME, name)) {
				REX::ERROR("could not add the ammo name");
				return true;
			}
			AddPart(a_menu, name, 242, 242, 238);
			return true;
		}

		bool Draw(const Look& a_look, Value& a_rounds, const Value& a_drawing, const Value& a_clip)
		{
			Value graphics;
			if (!Child(a_drawing, "graphics", graphics)) {
				return false;
			}
			graphics.Invoke("clear");

			const double left = a_look.right - Text::Width(a_look.rounds, ROUNDS_SIZE);
			if (!a_look.rounds.empty()) {
				DrawWhite(graphics, Text::Outline(a_look.rounds, ROUNDS_SIZE, left, a_look.roundsY + 33.0));
			}
			// Select Fire puts its selector 5 left of the field. Room for three digits is kept free, so that the
			// selector stays put while the count changes.
			movedTo = std::min({ roundsX, left - 5.0, a_look.right - Text::Width("000", ROUNDS_SIZE) - 5.0 });
			a_rounds.SetMember("x", movedTo);

			// Magazines hides the field when it draws magazines there.
			double       nameRight = a_look.reserveX - 5.0;
			const double middle = a_look.reserveY + 21.0;
			if (!a_look.reserve.empty()) {
				const double reserveLeft = a_look.right - Text::Width(a_look.reserve, RESERVE_SIZE);
				DrawWhite(graphics, Text::Outline(a_look.reserve, RESERVE_SIZE, reserveLeft, middle + Middle(RESERVE_SIZE)));
				nameRight = reserveLeft - 8.0;
			}
			const double nameLeft = nameRight - Text::Width(a_look.name, NAME_SIZE);

			// over the full width of what is above and below it, and a little past the selector
			const double lineLeft = std::min({ movedTo - (a_look.selectorWidth > 0.0 ? 7.0 + a_look.selectorWidth : 0.0), a_look.reserveX, a_look.name.empty() ? a_look.reserveX : nameLeft });
			DrawWhite(graphics, Meters::Box(lineLeft, a_look.reserveY - 1.0, a_look.right, a_look.reserveY + 1.0));

			if (Value name; Child(a_clip, NAME, name) && Child(name, "graphics", graphics)) {
				graphics.Invoke("clear");
				DrawWhite(graphics, Text::Outline(a_look.name, NAME_SIZE, nameLeft, middle + Middle(NAME_SIZE)));
			}
			return true;
		}

		Look   shown;
		double roundsX{ 0.0 };   // of the field, where the interface files or a HUD layout put it
		double movedTo{ NAN };  // where this put it
	};
}
