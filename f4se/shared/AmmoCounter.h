#pragma once

#include "AmmoCounterDraw.h"
#include "Shapes.h"

#include <RE/Fallout.h>

#include <algorithm>

// Adds drawings to the HUD's ammo counter while the game runs, so no copy of HUDMenu.swf is needed.
// Call this only from HUDMenu::AdvanceMovie, which runs on the thread that may touch the HUD.
namespace AmmoCounter
{
	using Scaleform::GFx::Value;

	// The game's own object for the ammo counter. It leads to the clip wherever the interface has put it.
	inline Value* Find(const RE::HUDMenu& a_menu)
	{
		static const auto vtable = RE::VTABLE::HUDAmmoCounter[0].address();
		for (const auto& part : a_menu.hudObjects) {
			if (part && *reinterpret_cast<const std::uintptr_t*>(part.get()) == vtable) {
				return part.get();
			}
		}
		return nullptr;
	}

	// White, because the HUD tints the whole counter in its own color.
	inline bool Draw(Value& a_graphics, const Shapes::Shape& a_shape)
	{
		const std::array<Value, 2> fill{ Value(0xFFFFFFu), Value(a_shape.alpha) };
		if (!a_graphics.Invoke("beginFill", fill)) {
			return false;
		}
		for (const auto& contour : a_shape.contours) {
			for (std::size_t i = 0; i < contour.size(); ++i) {
				const std::array<Value, 2> point{ Value(contour[i][0]), Value(contour[i][1]) };
				if (!a_graphics.Invoke(i == 0 ? "moveTo" : "lineTo", point)) {
					return false;
				}
			}
		}
		return a_graphics.Invoke("endFill");
	}

	// One plugin's drawing in the counter.
	class Drawing
	{
	public:
		// a_name must differ between plugins. a_field is the counter's text field the drawing is placed on:
		// the shapes use its coordinates, and follow when a HUD layout moves or scales it.
		Drawing(const char* a_name, const char* a_field) :
			name(a_name), field(a_field)
		{}

		// Shows the shapes, or hides the drawing if there are none. a_redraw is false if they are the same as
		// last time. Returns false if it can't be shown, so that the caller doesn't try again.
		bool Show(const RE::HUDMenu& a_menu, const std::vector<Shapes::Shape>& a_shapes, bool a_redraw, bool a_replacesField = false) const
		{
			auto* const clip = Find(a_menu);
			Value       text;
			if (!clip || !clip->IsObject() || !a_menu.uiMovie || !clip->GetMember(field, &text) || !text.IsObject()) {
				REX::ERROR("the HUD has no ammo counter as expected, so nothing is added to it");
				return false;
			}

			const bool show = !a_shapes.empty();
			Value      sprite;
			const bool hasSprite = clip->GetMember(name, &sprite) && sprite.IsObject();
			if (!hasSprite) {
				if (!show) {
					return true;
				}
				if (!Add(*a_menu.uiMovie, *clip, sprite)) {
					REX::ERROR("could not add icons to the ammo counter");
					return false;
				}
				REX::INFO("added the icons to the ammo counter");
			}
			if (NeedsDraw(show, a_redraw, !hasSprite)) {
				Value graphics;
				if (!sprite.GetMember("graphics", &graphics) || !graphics.IsObject() || !graphics.Invoke("clear") ||
					!std::all_of(a_shapes.begin(), a_shapes.end(), [&](const auto& shape) { return Draw(graphics, shape); })) {
					sprite.SetMember("visible", false);
					if (a_replacesField) {
						text.SetMember("visible", true);
					}
					REX::ERROR("could not draw on the ammo counter");
					return false;
				}
			}
			for (const auto* member : { "x", "y", "scaleX", "scaleY", "rotation" }) {
				if (Value value; text.GetMember(member, &value)) {
					sprite.SetMember(member, value);
				}
			}
			sprite.SetMember("visible", show);
			if (a_replacesField) {
				text.SetMember("visible", !show);
			}
			return true;
		}

	private:
		// The game copies only the area of the counter to the screen. That area grows with what is in the clip.
		bool Add(Scaleform::GFx::Movie& a_movie, Value& a_clip, Value& a_sprite) const
		{
			a_movie.CreateObject(&a_sprite, "flash.display.Sprite");
			return a_sprite.IsObject() && a_clip.Invoke("addChild", std::array<Value, 1>{ a_sprite }) && a_clip.SetMember(name, a_sprite);
		}

		const char* name;
		const char* field;
	};

	// Decides when a drawing has to be brought up to date.
	template <class State>
	class Refresh
	{
	public:
		// Call it on every update of the HUD. Calls a_show(redraw) when a_wanted changed, for a new HUD, and
		// twice a second, because the layout can change at any time. Stops for this HUD once a_show fails.
		template <class F>
		void Update(const RE::HUDMenu& a_menu, float a_seconds, const State& a_wanted, F a_show)
		{
			// A replacement at the same address still gets its missing sprite drawn by Show on the next layout check.
			const bool newMovie = movie != a_menu.uiMovie.get();
			if (newMovie) {
				movie = a_menu.uiMovie.get();
				failed = false;
			}
			if (failed) {
				return;
			}
			const bool changed = newMovie || a_wanted != shown;
			age += a_seconds;
			if (!changed && age < 0.5f) {
				return;
			}
			age = 0.0f;
			failed = !a_show(changed);
			shown = a_wanted;
		}

	private:
		State       shown{};
		float       age{ 0.0f };
		const void* movie{ nullptr };
		bool        failed{ false };
	};
}
