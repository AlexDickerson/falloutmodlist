#include "Fixes.h"

// The Pip-Boy stays equipped, but its model on the arm shows only while its menu is in use. The screen is part of the
// model, so the game needs it then.

namespace
{
	bool InUse()
	{
		const auto pipboy = RE::PipboyManager::GetSingleton();
		if (pipboy && (pipboy->pipboyOpening || pipboy->pipboyClosing)) {  // the arm is being raised or lowered
			return true;
		}
		const auto ui = RE::UI::GetSingleton();
		return ui && ui->GetMenuOpen("PipboyMenu");
	}

	// The game can load the model again at any time, so this runs each frame rather than once.
	void Show(RE::PlayerCharacter& a_player, bool a_show)
	{
		for (const bool firstPerson : { true, false }) {
			const auto biped = a_player.GetBiped(firstPerson);  // keeps it alive while we use it
			if (!biped) {
				continue;
			}
			const auto model = biped->object[std::to_underlying(RE::BIPED_OBJECT::kPipboy)].partClone.get();
			if (model && model->GetAppCulled() == a_show) {
				model->SetAppCulled(!a_show);
			}
		}
	}

	struct PlayerUpdate
	{
		static void Hook(RE::PlayerCharacter* a_player, float a_delta)
		{
			original(a_player, a_delta);
			Show(*a_player, InUse());
		}

		static inline REL::Relocation<decltype(&Hook)> original;
	};

	// The menu pauses the game, and a terminal or a script can open it without the arm being raised first.
	class MenuSink : public RE::BSTEventSink<RE::MenuOpenCloseEvent>
	{
		RE::BSEventNotifyControl ProcessEvent(const RE::MenuOpenCloseEvent& a_event, RE::BSTEventSource<RE::MenuOpenCloseEvent>*) override
		{
			const auto player = RE::PlayerCharacter::GetSingleton();
			if (player && a_event.opening && a_event.menuName == std::string_view{ "PipboyMenu" }) {
				Show(*player, true);
			}
			return RE::BSEventNotifyControl::kContinue;
		}
	};
}

bool Fixes::HidePipboy()
{
	const auto ui = RE::UI::GetSingleton();
	if (!ui) {
		return false;
	}
	static MenuSink sink;
	ui->RegisterSink<RE::MenuOpenCloseEvent>(&sink);
	REL::Relocation<std::uintptr_t> player{ RE::PlayerCharacter::VTABLE[0] };
	PlayerUpdate::original = player.write_vfunc(0xCF, PlayerUpdate::Hook);
	return true;
}
