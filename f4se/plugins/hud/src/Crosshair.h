#pragma once

#include "Draw.h"

#include <array>
#include <string>

namespace Draw
{
	// Nothing in the middle of the screen while a weapon is out, and a dot while it is put away. The brackets on
	// something usable stay the game's, and so do hit markers and the sneak indicator, which are other parts of the HUD.
	class Crosshair
	{
	public:
		// False if it can't be done, so that it isn't tried again on this HUD.
		bool Update(RE::HUDMenu& a_menu, bool a_game, bool a_weaponOut, bool a_brackets)
		{
			Value holder;
			Value base;
			Value ticks;
			Value clips;
			Value parent;
			if (!a_menu.uiMovie || !a_menu.uiMovie->GetVariable(&holder, "root.CenterGroup_mc.HUDCrosshair_mc") || !holder.IsObject() ||
				!Child(holder, "CrosshairBase_mc", base) || !Child(base, "CrosshairTicks_mc", ticks) || !Child(base, "CrosshairClips_mc", clips) ||
				!Child(holder, "parent", parent)) {
				REX::ERROR("the HUD has no crosshair as expected, so it keeps the game's");
				return false;
			}
			Value dot;
			if (!Child(holder, NAME, dot)) {
				if (!AddSprite(*a_menu.uiMovie, parent, holder, NAME, dot)) {
					REX::ERROR("could not draw the dot, so the game's crosshair stays");
					return false;
				}
				if (Value graphics; Child(dot, "graphics", graphics)) {
					graphics.Invoke("beginFill", std::array<Value, 1>{ Value(0xFFFFFFu) });
					graphics.Invoke("drawCircle", std::array<Value, 3>{ Value(0.0), Value(0.0), Value(RADIUS) });
					graphics.Invoke("endFill");
				}
				green = AddPart(a_menu, dot, 18, 255, 21);
				hidden = false;
				REX::INFO("the crosshair is ours to switch off");
			}

			// The game plays one clip for each change of the crosshair, named "from_to". The ones that end in the
			// brackets for something usable or for a companion's order stay.
			if (!a_game || hidden) {
				const double alpha = a_game ? 1.0 : 0.0;
				ticks.SetMember("alpha", alpha);
				for (const auto* from : STATES) {
					for (const auto* to : STATES) {
						const std::string name = std::string{ from } + "_" + to;
						// The brackets need gear that shows names.
						const bool brackets = std::string_view{ to } == "Activate" || std::string_view{ to } == "Command";
						if (Value clip; Child(clips, name.c_str(), clip)) {
							clip.SetMember("alpha", brackets ? (a_game || a_brackets ? 1.0 : 0.0) : alpha);
						}
					}
				}
				hidden = !a_game;
			}

			const auto* const part = Find(a_menu, RE::VTABLE::HUDCrosshair[0]);
			const bool        room = !part || part->hudModes.canBeVisible;
			const bool        show = !a_game && !a_weaponOut && room && Visible(holder) && Visible(base);
			dot.SetMember("x", Number(holder, "x", 0.0) + Number(base, "x", 0.0));
			dot.SetMember("y", Number(holder, "y", 0.0) + Number(base, "y", 0.0));
			dot.SetMember("visible", show);
			if (part && green) {
				CopyColor(*green, *part);
			}
			return true;
		}

	private:
		static constexpr const char*                NAME{ "ironManDot" };
		static constexpr std::array<const char*, 5> STATES{ "None", "Dot", "Standard", "Activate", "Command" };
		static constexpr double                     RADIUS{ 1.5 };

		RE::BSGFxShaderFXTarget* green{ nullptr };  // of the current HUD
		bool                     hidden{ false };
	};
}
