#pragma once

#include "Draw.h"
#include "Meters.h"

#include <array>
#include <string>
#include <vector>

namespace Draw
{
	struct Follower
	{
		std::string name;
		double      health{ 1.0 };  // as a share of the most they can have now
		double      points{ 1.0 };
		bool        robot{ false };

		bool operator==(const Follower&) const = default;
	};

	// Who follows the player, above the player's own health: name, health and action points, and the Stimpaks the
	// player carries for them. Shows in a fight and while one of them is hurt.
	class Companions
	{
	public:
		static constexpr std::size_t MOST{ 2 };

		// False if it can't be shown, so that it isn't tried again on this HUD.
		bool Update(RE::HUDMenu& a_menu, float a_seconds, const std::vector<Follower>& a_followers, std::uint32_t a_stimpaks, bool a_fight, bool a_on)
		{
			auto* const health = Find(a_menu, RE::VTABLE::HUDPlayerHealthMeter[0]);
			if (!a_menu.uiMovie || !health || !health->IsObject()) {
				REX::ERROR("the HUD has no health bar, so companion status doesn't show");
				return false;
			}
			if (Value first; !Child(*health, NAMES[0], first)) {
				if (!Add(a_menu, *health)) {
					REX::ERROR("could not draw next to the health bar, so companion status doesn't show");
					return false;
				}
				fade = {};
				drawn = false;
			}

			bool shows = a_fight;
			for (const auto& follower : a_followers) {
				shows = shows || follower.health < Meters::FULL;
			}
			const double faded = fade.Update(shows && !a_followers.empty(), a_seconds);
			const double opacity = a_on && health->hudModes.canBeVisible && !a_followers.empty() ? Meters::Stepped(faded) : 0.0;
			if (!drawn || opacity != shownOpacity || (opacity > 0.0 && (a_followers != shown || a_stimpaks != shownStimpaks))) {
				if (!Draw(*health, a_followers, a_stimpaks, opacity)) {
					REX::ERROR("could not draw companion status");
					return false;
				}
				drawn = true;
				shown = a_followers;
				shownStimpaks = a_stimpaks;
				shownOpacity = opacity;
			}

			if (const auto* const counter = Find(a_menu, RE::VTABLE::HUDAmmoCounter[0]); counter && green) {
				green->shaderFX = counter->shaderFX;
			}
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
				sprite.SetMember("visible", opacity > 0.0);
			}
			return true;
		}

	private:
		static constexpr std::array<const char*, 2> NAMES{ "ironManCompanionGreen", "ironManCompanionWhite" };

		static constexpr double LEFT{ -41.0 };  // as the player's own block
		static constexpr double SIZE{ 15.0 };
		static constexpr double BOTTOM{ -33.0 };  // of the last companion, above the player's health
		static constexpr double EACH{ 36.0 };

		bool Add(RE::HUDMenu& a_menu, Value& a_health)
		{
			Value parent;
			if (!Child(a_health, "parent", parent)) {
				return false;
			}
			std::array<Value, 2> sprites;
			for (std::size_t i = 0; i < NAMES.size(); ++i) {
				if (!AddSprite(*a_menu.uiMovie, parent, a_health, NAMES[i], sprites[i])) {
					return false;
				}
			}
			green = AddPart(a_menu, sprites[0], 18, 255, 21);
			AddPart(a_menu, sprites[1], 242, 242, 238);
			return true;
		}

		static void Bar(Value& a_graphics, double a_top, double a_height, double a_share, double a_alpha)
		{
			constexpr double RIGHT{ Meters::Bar::RIGHT };
			constexpr double LINE{ 1.0 };
			Fill(a_graphics, Meters::Box(LEFT, a_top, RIGHT, a_top + a_height), 0x000000u, 0.0, 0.62 * a_alpha);
			Fill(a_graphics, Meters::Box(LEFT, a_top, RIGHT, a_top + LINE), 0xFFFFFFu, 0.0, a_alpha);
			Fill(a_graphics, Meters::Box(LEFT, a_top + a_height - LINE, RIGHT, a_top + a_height), 0xFFFFFFu, 0.0, a_alpha);
			Fill(a_graphics, Meters::Box(LEFT, a_top + LINE, LEFT + LINE, a_top + a_height - LINE), 0xFFFFFFu, 0.0, a_alpha);
			Fill(a_graphics, Meters::Box(RIGHT - LINE, a_top + LINE, RIGHT, a_top + a_height - LINE), 0xFFFFFFu, 0.0, a_alpha);
			if (a_share > 0.0) {
				Fill(a_graphics, Meters::Box(LEFT + 2.0, a_top + 2.0, LEFT + 2.0 + (RIGHT - LEFT - 4.0) * a_share, a_top + a_height - 2.0), 0xFFFFFFu, 0.0, a_alpha);
			}
		}

		static bool Draw(const Value& a_health, const std::vector<Follower>& a_followers, std::uint32_t a_stimpaks, double a_alpha)
		{
			std::array<Value, 2> graphics;
			for (std::size_t i = 0; i < NAMES.size(); ++i) {
				Value sprite;
				if (!Child(a_health, NAMES[i], sprite) || !Child(sprite, "graphics", graphics[i])) {
					return false;
				}
				graphics[i].Invoke("clear");
			}
			if (a_alpha <= 0.0) {
				return true;
			}
			const auto count = std::min(a_followers.size(), MOST);
			for (std::size_t i = 0; i < count; ++i) {
				const auto&  follower = a_followers[i];
				const double top = BOTTOM - EACH * static_cast<double>(count - i);
				const double line = top + 13.0;  // the line the words stand on
				DrawWhite(graphics[1], Text::Outline(follower.name, SIZE, LEFT, line), a_alpha);
				// Stimpaks don't mend a robot.
				if (!follower.robot) {
					const auto   number = std::to_string(a_stimpaks);
					const double at = Meters::Bar::RIGHT - Text::Width(number, SIZE);
					DrawWhite(graphics[1], Text::Outline(number, SIZE, at, line), a_alpha);
					for (const auto& box : { Meters::Box(at - 18.0, line - 8.0, at - 15.0, line - 3.0), Meters::Box(at - 15.0, line - 9.0, at - 7.0, line - 2.0),
							 Meters::Box(at - 7.0, line - 6.0, at - 4.0, line - 5.0) }) {
						Fill(graphics[0], box, 0xFFFFFFu, 0.0, a_alpha);
					}
				}
				Bar(graphics[0], top + 17.0, 7.0, follower.health, a_alpha);
				Bar(graphics[0], top + 26.0, 5.0, follower.points, a_alpha);
			}
			return true;
		}

		RE::BSGFxShaderFXTarget* green{ nullptr };  // of the current HUD
		Meters::Fade             fade;
		std::vector<Follower>    shown;
		std::uint32_t            shownStimpaks{ 0 };
		double                   shownOpacity{ 0.0 };
		bool                     drawn{ false };
	};
}
