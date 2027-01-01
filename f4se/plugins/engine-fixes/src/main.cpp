#include "Fixes.h"
#include "Settings.h"

#include <Startup.h>

namespace
{
	struct Fix
	{
		const char* key;  // in the INI
		const char* name;
		bool (*apply)();
	};

	constexpr std::array AT_LOAD{
		Fix{ "bLockpickAngle", "a new lockpick keeps the angle", Fixes::LockpickAngle },
		Fix{ "bCraftingHighlight", "no glow at workbenches", Fixes::CraftingHighlight },
		Fix{ "bPreviewHighlight", "no glow in item previews", Fixes::PreviewHighlight },
		Fix{ "bCreationClub", "no Creation Club in the main menu", Fixes::CreationClub },
		Fix{ "bMessageOfTheDay", "no message of the day", Fixes::MessageOfTheDay },
		Fix{ "bSilentPlayer", "the player has no voice", Fixes::SilentPlayer },
		Fix{ "bStrayHits", "neutral people forgive stray hits", Fixes::StrayHits },
		Fix{ "bCompanionCollision", "the player walks through companions", Fixes::CompanionCollision },
		Fix{ "bGreetings", "people greet only those who face them", Fixes::Greetings },
		Fix{ "bReloadAndView", "the view stays during a reload", Fixes::ReloadAndView },
		Fix{ "bCompanionCarryWeight", "real carry weight of companions", Fixes::CompanionCarryWeight },
		Fix{ "bPipboyMusic", "no music stations on the Pip-Boy", Fixes::PipboyMusic },
		Fix{ "bScopeZoom", "the gun stays upright in high zoom", Fixes::ScopeZoom },
		Fix{ "bZoomSensitivity", "turning while aiming follows the magnification", Fixes::ZoomSensitivity },
		Fix{ "bWetMaterialCrash", "no crash from wet reflections without an environment map", Fixes::WetMaterialCrash },
		Fix{ "bGunView", "the gun has its own field of view", Fixes::GunView },
		Fix{ "bLateReload", "a reload fills the gun though its animation ends on that step", Fixes::LateReloadComplete },
		Fix{ "bReloadEnd", "a shot right after a shell by shell reload leaves it finished", Fixes::EarlyReloadEnd },
		Fix{ "bLastShell", "the Remington 870 counts its last shell before the pump", Fixes::LastShellCount },
		Fix{ "bAnimationSets", "room for more than 127 sets of animations", Fixes::AnimationSets },
		Fix{ "bTextureUploads", "a texture is loaded before its data goes away", Fixes::TextureUploads },
		Fix{ "bLowerGun", "an unused gun is lowered", Fixes::LowerGun },
	};

	constexpr std::array AFTER_LOAD{
		Fix{ "bOutfitRedress", "NPCs keep their outfits when inventory changes", Fixes::OutfitRedress },
	};

	constexpr std::array AT_DATA{
		Fix{ "bInteriorFog", "no fog in interiors", Fixes::InteriorFog },
		Fix{ "bCraftingHighlight", "only outlines at armor and robot workbenches", Fixes::OutlineHighlight },
		Fix{ "bGreetings", "greeting distance", Fixes::GreetingDistance },
		Fix{ "bPipboyMusic", "all four music stations found", Fixes::PipboyMusicStations },
		Fix{ "bStationsOnAir", "radio stations broadcast without the main quest", Fixes::StationsOnAir },
		Fix{ "bHidePipboy", "the Pip-Boy shows on the arm only while it is in use", Fixes::HidePipboy },
		Fix{ "bZoomSensitivity", "scope lenses slow the turning, and the slider works without a restart", Fixes::ZoomSensitivityScopes },
		Fix{ "bRimLight", "a faint rim light on people and things", Fixes::RimLight },
		Fix{ "bWorkshopHighlight", "no flash on the workshop highlight", Fixes::WorkshopHighlight },
		Fix{ "bLeftoverBench", "leaving a workbench never leaves the player stuck", Fixes::LeftoverBench },
	};

	void Apply(std::span<const Fix> a_fixes)
	{
		for (const auto& fix : a_fixes) {
			if (Settings::Read("Fixes", fix.key, 1) == 0) {
				REX::INFO("off: {}", fix.name);
			} else if (fix.apply()) {
				REX::INFO("on: {}", fix.name);
			} else {
				REX::ERROR("not possible: {}. The game's code isn't as expected, or another mod changed it first", fix.name);
			}
		}
	}

	void OnMessage(F4SE::MessagingInterface::Message* a_message)
	{
		static bool done = false;
		if (a_message->type == F4SE::MessagingInterface::kPostLoad) {
			Apply(AFTER_LOAD);
		} else if (a_message->type == F4SE::MessagingInterface::kGameDataReady && a_message->data && !std::exchange(done, true)) {
			Fixes::ProneView();
			Apply(AT_DATA);
		} else if (a_message->type == F4SE::MessagingInterface::kPostLoadGame) {
			Fixes::LeavePipboyMusic();
			Fixes::KeepStationsOnAir();
			Fixes::FreeSavedBenchLock();
			Fixes::SetGunView();
		}
	}
}

// F4SE 0.6.23 loads a plugin only if it exports F4SEPlugin_Query as well as F4SEPlugin_Load.
F4SE_PLUGIN_QUERY(const F4SE::QueryInterface* a_f4se, F4SE::PluginInfo* a_info)
{
	a_info->infoVersion = F4SE::PluginInfo::kVersion;
	a_info->name = "EngineFixes";
	a_info->version = 1;
	return !a_f4se->IsEditor() && a_f4se->RuntimeVersion() == F4SE::RUNTIME_1_10_163;
}

F4SE_PLUGIN_LOAD(const F4SE::LoadInterface* a_f4se)
{
	if (a_f4se->IsEditor() || a_f4se->RuntimeVersion() != F4SE::RUNTIME_1_10_163) {
		return false;
	}
	Startup::Init(a_f4se, { .trampoline = true, .trampolineSize = 1024 });

	Apply(AT_LOAD);
	F4SE::GetMessagingInterface()->RegisterListener(OnMessage);

	// Returning false would unload the DLL while the game still calls its hooks.
	return true;
}
