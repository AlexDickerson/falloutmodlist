#include "Breaking.h"
#include "Prompts.h"

#include <Feature.h>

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

namespace Features
{
	void Interactions(Feature& a_feature);
}

void Features::Interactions(Feature& a_feature)
{
	a_feature.Listen(OnMessage);
}
