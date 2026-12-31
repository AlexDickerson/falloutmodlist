#include "Conversation.h"

#include <Startup.h>
#include <chrono>
#include <mutex>

#define NOGDI
#include <PrismaUI_F4_API.h>

namespace
{
	using Clock = std::chrono::steady_clock;
	constexpr auto ini = ".\\Data\\F4SE\\Plugins\\DialogueDeck.ini";
	PRISMA_UI_API::IVPrismaUI11* ui{};
	PrismaView view{};
	Deck::Conversation trial;
	std::recursive_mutex state;
	bool driver{}, probe{}, loaded{}, ready{};
	Clock::time_point requested{};

	bool Valid()
	{
		return ui && view && ui->IsValid(view);
	}

	void Close()
	{
		trial.Close();
		if (Valid()) {
			ui->Unfocus(view);
			ui->Hide(view);
			ui->InteropCall(view, "hideDeck", "");
		}
	}

	bool Available()
	{
		const auto menus = RE::UI::GetSingleton();
		const auto player = RE::PlayerCharacter::GetSingleton();
		// A console visit can enter a cell without the new-game or post-load message.
		return menus && player && (loaded || (driver && player->GetParentCell())) && !player->IsDead(false) &&
		       !menus->GameIsPaused() && !menus->GetMenuOpen("DialogueMenu") &&
		       !menus->GetMenuOpen("PipboyMenu");
	}

	void Present()
	{
		const auto json = trial.Page();
		REX::INFO("Deck node {}", json);
		if (!driver) {
			// Keep the view hidden and input free until this exact render is acknowledged.
			requested = Clock::now();
			trial.waiting = true;
			ui->InteropCall(view, "showDeck", json.c_str());
		}
	}

	void Action(const char* text, void*)
	{
		const std::scoped_lock lock{ state };
		if (!text || !trial.count) {
			return;
		}
		if (!driver && (!Valid() || !Available())) {
			Close();
			return;
		}

		const int previous = trial.count;
		const auto event = trial.Receive(text);
		switch (event) {
		case Deck::Event::focus:
			if (Clock::now() - requested > std::chrono::seconds(3) ||
				ui->HasAnyActiveFocus() || ui->IsAnyPanelVisible(view)) {
				Close();
				return;
			}
			ui->Show(view);
			if (!ui->Focus(view, false)) {
				Close();
				REX::INFO("Deck focus failed, stock controls retained");
			}
			break;
		case Deck::Event::advance:
			REX::INFO("Deck skipped to line {}", trial.line);
			if (!driver) {
				ui->Unfocus(view);
				ui->Hide(view);
			}
			Present();
			break;
		case Deck::Event::result:
			if (const auto command = trial.Probe(event, driver, !Startup::CopyFolder().empty(), probe);
				!command.empty() && Available()) {
				// Same command API as Console Bridge. Never execute page input.
				RE::Console::ExecuteCommand(command.c_str());
			}
			REX::INFO("Deck {} choices, selected {}, result {}, active=false", previous, text, trial.result);
			Close();
			break;
		case Deck::Event::leave:
			REX::INFO("Deck left, active=false");
			Close();
			break;
		default:
			REX::INFO("Deck ignored input, active=true result={}", trial.result);
		}
	}

	void Ready(PrismaView page)
	{
		const std::scoped_lock lock{ state };
		if (ui && page == view && Valid()) {
			ready = ui->BindGameThreadUIEvent(page, "deckAction", Action, nullptr);
			REX::INFO("Deck page binding {}", ready);
		}
	}

	void Key(int key)
	{
		const std::scoped_lock lock{ state };
		if (trial.count && (key == 27 || key == 115)) {
			Action(trial.Message("leave").c_str(), nullptr);
			return;
		}
		if (key == 118 || key == 119) {
			if (trial.count) {
				Close();
				REX::INFO("Deck cancelled, active=false");
				return;
			}
			if (Available() && trial.Start(key == 118 ? 7 : 14, true, ready && Valid(), driver)) {
				Present();
			} else {
				REX::INFO("Deck unavailable, stock controls retained");
			}
		} else if (driver && trial.count) {
			if (key == 112) {
				Action(trial.Message("5").c_str(), nullptr);
			} else if (key == 113) {
				Action(trial.Message(std::to_string(trial.count)).c_str(), nullptr);
			} else if (key == 114) {
				Action(trial.Message("skip").c_str(), nullptr);
			}
		}
	}

	// Observe only, like Field Inventory's KeyHandler. Never consume stock inputs.
	class Keys final : public RE::BSInputEventUser
	{
		bool ShouldHandleEvent(const RE::InputEvent* event) override
		{
			const auto button = event ? event->As<RE::ButtonEvent>() : nullptr;
			if (button && button->device == RE::INPUT_DEVICE::kKeyboard && button->QJustPressed()) {
				const int key = button->idCode;
				if (key == 118 || key == 119 || key == 27 || key == 115 || (driver && key >= 112 && key <= 114)) {
					F4SE::GetTaskInterface()->AddTask([key]() { Key(key); });
				}
			}
			return false;
		}
	};

	void Message(F4SE::MessagingInterface::Message* message)
	{
		const std::scoped_lock lock{ state };
		switch (message->type) {
		case F4SE::MessagingInterface::kGameDataReady:
			if (static bool started = false; message->data && !std::exchange(started, true)) {
				static Keys keys;
				if (!driver) {
					ui = PRISMA_UI_API::RequestPluginAPI<PRISMA_UI_API::IVPrismaUI11>();
					if (!ui) {
						REX::INFO("Deck missing provider, stock controls retained");
						return;
					}
				}
				if (const auto controls = RE::MenuControls::GetSingleton()) {
					controls->RegisterHandler(&keys);
					REX::INFO("Deck keys registered, driver={}", driver);
				}
			}
			break;
		case F4SE::MessagingInterface::kPreLoadGame:
			loaded = false;
			Close();
			break;
		case F4SE::MessagingInterface::kNewGame:
		case F4SE::MessagingInterface::kPostLoadGame:
			loaded = true;
			if (ui && !Valid()) {
				ready = false;
				view = ui->CreateView("DialogueDeck/index.html", Ready);
				if (view) {
					ui->SetViewRole(view, PRISMA_UI_API::ViewRole::kPanel);
					ui->SetViewOwnsEscape(view, true);
					ui->Hide(view);
				}
			}
			break;
		}
	}
}

F4SE_PLUGIN_QUERY(const F4SE::QueryInterface* f4se, F4SE::PluginInfo* info)
{
	info->infoVersion = F4SE::PluginInfo::kVersion;
	info->name = "DialogueDeck";
	info->version = 1;
	return !f4se->IsEditor() && f4se->RuntimeVersion() == F4SE::RUNTIME_1_10_163;
}

F4SE_PLUGIN_LOAD(const F4SE::LoadInterface* f4se)
{
	if (f4se->IsEditor() || f4se->RuntimeVersion() != F4SE::RUNTIME_1_10_163) {
		return false;
	}
	Startup::Init(f4se);
	if (!REX::W32::GetPrivateProfileIntA("Test", "bEnabled", 0, ini)) {
		REX::INFO("Deck disabled, no handlers registered");
		return true;
	}
	driver = REX::W32::GetPrivateProfileIntA("Test", "bDriver", 0, ini) != 0;
	probe = REX::W32::GetPrivateProfileIntA("Test", "bCountCaps", 0, ini) != 0;
	if (!F4SE::GetMessagingInterface()->RegisterListener(Message)) {
		REX::ERROR("Deck listener unavailable, stock controls retained");
	}
	return true;
}
