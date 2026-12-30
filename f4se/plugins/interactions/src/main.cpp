#include "Breaking.h"
#include "Prompts.h"

#include <Startup.h>

namespace
{
	std::atomic<bool> loaded{ false };  // a new game or save, whose player may lack our perks

	class MenuSink : public RE::BSTEventSink<RE::MenuOpenCloseEvent>
	{
		RE::BSEventNotifyControl ProcessEvent(const RE::MenuOpenCloseEvent& a_event, RE::BSTEventSource<RE::MenuOpenCloseEvent>*) override
		{
			if (!a_event.opening) {
				if (a_event.menuName == std::string_view{ "PauseMenu" }) {
					Prompts::ReadSettings();  // MCM opens from there and saves each change right away
					Breaking::ReadSettings();
				} else if (a_event.menuName == std::string_view{ "LoadingMenu" }) {
					loaded = true;
				}
			}
			return RE::BSEventNotifyControl::kContinue;
		}
	};

	// Each frame that the game isn't paused.
	struct PlayerUpdate
	{
		static void Hook(RE::PlayerCharacter* a_player, float a_delta)
		{
			original(a_player, a_delta);
			if (loaded.exchange(false)) {
				Prompts::GivePerks(*a_player);
			}
			Prompts::Update(*a_player);
			Breaking::Update(*a_player);
		}

		static inline REL::Relocation<decltype(&Hook)> original;
	};

	void Start()
	{
		static MenuSink menus;

		const auto ui = RE::UI::GetSingleton();
		if (!RE::TESDataHandler::GetSingleton() || !ui) {
			REX::ERROR("the game isn't ready, so nothing is added");
			return;
		}
		Prompts::ReadSettings();
		Breaking::ReadSettings();
		Prompts::Install();
		Breaking::Install();
		ui->RegisterSink(&menus);
		REL::Relocation<std::uintptr_t> player{ RE::PlayerCharacter::VTABLE[0] };
		PlayerUpdate::original = player.write_vfunc(0xCF, PlayerUpdate::Hook);
	}

	void OnMessage(F4SE::MessagingInterface::Message* a_message)
	{
		switch (a_message->type) {
		case F4SE::MessagingInterface::kGameDataReady:
			if (static bool started = false; a_message->data && !std::exchange(started, true)) {
				Start();
			}
			break;
		case F4SE::MessagingInterface::kPreLoadGame:
			Prompts::Forget();
			Breaking::Forget();
			break;
		default:
			break;
		}
	}
}

// F4SE 0.6.23 loads a plugin only if it exports F4SEPlugin_Query as well as F4SEPlugin_Load.
F4SE_PLUGIN_QUERY(const F4SE::QueryInterface* a_f4se, F4SE::PluginInfo* a_info)
{
	a_info->infoVersion = F4SE::PluginInfo::kVersion;
	a_info->name = "Interactions";
	a_info->version = 1;
	return !a_f4se->IsEditor() && a_f4se->RuntimeVersion() == F4SE::RUNTIME_1_10_163;
}

F4SE_PLUGIN_LOAD(const F4SE::LoadInterface* a_f4se)
{
	if (a_f4se->IsEditor() || a_f4se->RuntimeVersion() != F4SE::RUNTIME_1_10_163) {
		return false;
	}
	Startup::Init(a_f4se, {});
	return F4SE::GetMessagingInterface()->RegisterListener(OnMessage);
}
