#pragma once

#include "Draw.h"
#include "Meters.h"

namespace Draw
{
	// Health, radiation and action points in one block. The game keeps filling in its own bars, which this hides and
	// draws again. The block sits where the game has the health bar, at its own size.
	class Vitals
	{
	public:
		// The numbers are the player's current points. False if it can't be shown, so that it isn't tried again on this HUD.
		bool Update(RE::HUDMenu& a_menu, float a_seconds, float a_healthShare, int a_health, int a_points)
		{
			auto* const health = Find(a_menu, RE::VTABLE::HUDPlayerHealthMeter[0]);
			auto* const points = Find(a_menu, RE::VTABLE::HUDActionPointMeter[0]);
			Value       healthBar;
			Value       healingBar;
			Value       radiationBar;
			Value       pointsBar;
			if (!a_menu.uiMovie || !health || !points || !health->IsObject() || !points->IsObject() || !Child(*health, "MeterBar_mc", healthBar) ||
				!Child(*health, "Optional_mc", healingBar) || !Child(*health, "RadsBar_mc", radiationBar) || !Child(*points, "MeterBar_mc", pointsBar)) {
				REX::ERROR("the HUD has no health and action point bars as expected, so they keep their look");
				return false;
			}
			if (Value first; !Child(*health, NAMES[0], first)) {
				if (!Add(a_menu, *health)) {
					REX::ERROR("could not draw next to the health bar, so it keeps its look");
					return false;
				}
				healthFade = {};
				pointsFade = {};
				drawn = false;
				REX::INFO("health, radiation and action points have our look");
			}
			if (!HideChildren(*health) || !HideChildren(*points)) {
				REX::ERROR("could not hide the game's health and action point bars");
				return false;
			}

			Meters::State state;
			state.health = Meters::Rounded(Meters::HealthShare(Number(healthBar, "Percent", 0.0), a_healthShare));
			state.healing = Meters::Rounded(Number(healingBar, "Percent", 0.0));
			state.radiation = Meters::Rounded(Number(radiationBar, "Percent", 0.0));
			state.points = Meters::Rounded(Number(pointsBar, "Percent", 1.0));
			state.healthNumber = a_health;
			state.pointsNumber = a_points;

			// Whether the game has room for a bar right now, in this menu or in power armor. The clips' own alpha and
			// visibility don't tell, because the game and FallUI also hide them while the bar is full.
			const auto                  opacity = [](const RE::HUDComponentBase& a_part, double a_fade) { return a_part.hudModes.canBeVisible ? a_fade : 0.0; };
			// Action points are what VATS is about, so they show there even when full.
			const auto* const           ui = RE::UI::GetSingleton();
			const bool                  inVats = ui && ui->GetMenuOpen("VATSMenu");
			const std::array<double, 2> opaque{
				Meters::Stepped(opacity(*health, healthFade.Update(Meters::ShowsHealth(state), a_seconds))),
				Meters::Stepped(opacity(*points, pointsFade.Update(Meters::ShowsPoints(state) || inVats, a_seconds)))
			};
			if (!drawn || state != shown || opaque != shownRows) {
				if (!Draw(*health, state, opaque)) {
					REX::ERROR("could not draw health and action points");
					return false;
				}
				drawn = true;
				shown = state;
				shownRows = opaque;
			}

			// The colors that follow the HUD's take it from the ammo counter, which the game keeps up to date.
			if (const auto* const counter = Find(a_menu, RE::VTABLE::HUDAmmoCounter[0]); counter && green) {
				green->shaderFX = counter->shaderFX;
			}
			// Each row fades on its own, inside the drawing.
			const bool any = opaque[0] > 0.0 || opaque[1] > 0.0;
			for (const auto* name : NAMES) {
				Value sprite;
				if (!Child(*health, name, sprite)) {
					continue;
				}
				for (const auto* member : { "x", "y" }) {
					if (Value value; health->GetMember(member, &value)) {
						sprite.SetMember(member, value);
					}
				}
				sprite.SetMember("visible", any);
			}
			return true;
		}

	private:
		// One drawing for each color, in the order in which they are copied to the screen.
		static constexpr std::array<const char*, 3> NAMES{ "ironManVitalsGreen", "ironManVitalsWhite", "ironManVitalsRed" };

		static constexpr double LEFT{ -41.0 };
		static constexpr double RIGHT{ 173.0 };
		static constexpr double SIZE{ 15.0 };

		static constexpr Meters::Bar HEALTH{ -16.0, 9.0 };
		static constexpr Meters::Bar POINTS{ 4.0, 7.0, 1.0 };

		static bool HideChildren(Value& a_clip)
		{
			const auto count = static_cast<int>(Number(a_clip, "numChildren", 0.0));
			for (int i = 0; i < count; ++i) {
				Value child;
				if (!a_clip.Invoke("getChildAt", &child, std::array<Value, 1>{ Value(i) }) || !child.IsObject()) {
					return false;
				}
				child.SetMember("alpha", 0.0);
			}
			return count > 0;
		}

		bool Add(RE::HUDMenu& a_menu, Value& a_health)
		{
			Value parent;
			if (!Child(a_health, "parent", parent)) {
				return false;
			}
			std::array<Value, 3> sprites;
			for (std::size_t i = 0; i < NAMES.size(); ++i) {
				if (!AddSprite(*a_menu.uiMovie, parent, a_health, NAMES[i], sprites[i])) {
					return false;
				}
			}
			green = AddPart(a_menu, sprites[0], 18, 255, 21);
			AddPart(a_menu, sprites[1], 242, 242, 238);
			AddPart(a_menu, sprites[2], 255, 90, 77);
			return true;
		}

		static void DrawBar(Value& a_graphics, const Meters::Bar& a_bar, double a_share, double a_later, double a_alpha)
		{
			Fill(a_graphics, Meters::Box(a_bar.LEFT, a_bar.Top(), a_bar.RIGHT, a_bar.Bottom()), 0x000000u, 0.0, 0.62 * a_alpha);
			for (const auto& side : a_bar.Frame()) {
				Fill(a_graphics, side, 0xFFFFFFu, 0.0, a_alpha);
			}
			if (a_later > a_share) {
				Fill(a_graphics, Meters::Box(a_bar.At(a_share), a_bar.InnerTop(), a_bar.At(a_later), a_bar.InnerBottom()), 0xFFFFFFu, 0.0, 0.4 * a_alpha);
			}
			if (a_share > 0.0) {
				Fill(a_graphics, Meters::Box(a_bar.At(0.0), a_bar.InnerTop(), a_bar.At(a_share), a_bar.InnerBottom()), 0xFFFFFFu, 0.0, a_alpha);
			}
		}

		static void DrawNumber(Value& a_graphics, int a_number, double a_y, double a_alpha)
		{
			const auto text = std::to_string(std::max(0, a_number));
			DrawWithShadow(a_graphics, Text::Outline(text, SIZE, RIGHT - Text::Width(text, SIZE), a_y + Middle(SIZE)), a_alpha);
		}

		static bool Draw(const Value& a_health, const Meters::State& a_state, const std::array<double, 2>& a_rows)
		{
			std::array<Value, 3> graphics;
			for (std::size_t i = 0; i < NAMES.size(); ++i) {
				Value sprite;
				if (!Child(a_health, NAMES[i], sprite) || !Child(sprite, "graphics", graphics[i])) {
					return false;
				}
				graphics[i].Invoke("clear");
			}
			if (a_rows[0] > 0.0) {
				DrawWithShadow(graphics[0], Text::Outline("HP", SIZE, LEFT, HEALTH.y + Middle(SIZE)), a_rows[0]);
				DrawBar(graphics[0], HEALTH, a_state.health, std::min(a_state.healing, 1.0 - a_state.radiation), a_rows[0]);
				DrawNumber(graphics[1], a_state.healthNumber, HEALTH.y, a_rows[0]);
				if (a_state.radiation > 0.0) {
					for (const auto& stripe : Meters::Stripes(HEALTH.At(1.0 - a_state.radiation), HEALTH.InnerTop(), HEALTH.At(1.0), HEALTH.InnerBottom())) {
						Fill(graphics[2], stripe, 0xFFFFFFu, 0.0, a_rows[0]);
					}
				}
			}
			if (a_rows[1] > 0.0) {
				DrawWithShadow(graphics[0], Text::Outline("AP", SIZE, LEFT, POINTS.y + Middle(SIZE)), a_rows[1]);
				DrawBar(graphics[0], POINTS, a_state.points, 0.0, a_rows[1]);
				DrawNumber(graphics[1], a_state.pointsNumber, POINTS.y, a_rows[1]);
			}
			return true;
		}

		RE::BSGFxShaderFXTarget* green{ nullptr };  // of the current HUD
		Meters::Fade             healthFade;
		Meters::Fade             pointsFade;
		Meters::State            shown;
		std::array<double, 2>    shownRows{};
		bool                     drawn{ false };
	};
}
