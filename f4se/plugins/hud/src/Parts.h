#pragma once

#include "Draw.h"
#include "Gear.h"

#include <array>
#include <optional>
#include <utility>

namespace Draw
{
	// Takes the game's own parts off the screen while no gear gives them. What we draw ourselves is switched off by
	// its own code. Subtitles, tutorials, power armor and the crosshair are left alone.
	class Parts
	{
	public:
		void Update(RE::HUDMenu& a_menu, std::uint32_t a_has)
		{
			if (movie != a_menu.uiMovie.get()) {
				movie = a_menu.uiMovie.get();
				hidden = {};
			}
			const std::array<std::pair<REL::ID, std::uint32_t>, COUNT> parts{ {
				{ RE::VTABLE::HUDCompass[0], Gear::kCompass },
				{ RE::VTABLE::HUDFloatingQuestMarkers[0], Gear::kCompass },
				{ RE::VTABLE::HUDEnemyHealthMeter[0], Gear::kEnemy },
				{ RE::VTABLE::HUDStealthMeter[0], Gear::kStealth },
				{ RE::VTABLE::HUDPlayerHealthMeter[0], Gear::kVitals },
				{ RE::VTABLE::HUDActionPointMeter[0], Gear::kVitals },
				{ RE::VTABLE::HUDRadiationMeter[0], Gear::kVitals },
				{ RE::VTABLE::HUDActiveEffectsDisplay[0], Gear::kVitals },
				{ RE::VTABLE::HUDCriticalMeter[0], Gear::kVitals },
				{ RE::VTABLE::HUDAmmoCounter[0], Gear::kAmmo },
				{ RE::VTABLE::HUDExplosiveAmmoCounter[0], Gear::kAmmo },
				{ RE::VTABLE::HUDQuestUpdates[0], Gear::kMessages },
				{ RE::VTABLE::HUDObjectiveUpdates[0], Gear::kMessages },
				{ RE::VTABLE::HUDLocationText[0], Gear::kMessages },
				{ RE::VTABLE::HUDExperienceMeter[0], Gear::kMessages },
				{ RE::VTABLE::HUDQuestVaultBoy[0], Gear::kMessages },
				{ RE::VTABLE::HUDPerkVaultBoy[0], Gear::kMessages },
			} };
			for (std::size_t i = 0; i < parts.size(); ++i) {
				auto* const part = Find(a_menu, parts[i].first);
				if (!part || !part->IsObject()) {
					continue;
				}
				if (!(a_has & parts[i].second)) {
					if (!hidden[i]) {
						hidden[i] = Number(*part, "alpha", 1.0);
					}
					part->SetMember("alpha", 0.0);
				} else if (hidden[i]) {
					part->SetMember("alpha", *hidden[i]);  // what a HUD layout had set
					hidden[i].reset();
				}
			}
		}

	private:
		static constexpr std::size_t COUNT{ 17 };

		std::array<std::optional<double>, COUNT> hidden{};  // the alpha a part had before we took it away
		const void*                              movie{ nullptr };
	};
}
