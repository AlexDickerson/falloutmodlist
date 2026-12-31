#include "Conversation.h"
#include "Controls.h"

#include <Startup.h>
#include <atomic>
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
	Clock::time_point requested{}, focused{};
	Deck::Keys launch;
	Deck::Escape escape;
	Deck::Focus focus;
	std::atomic_bool holdMovement{};

	bool Valid()
	{
		return ui && view && ui->IsValid(view);
	}

	Deck::Diagnostic diagnostic;
	bool sampled{};
	Clock::time_point released{};
	unsigned sequence{};

	// UNVERIFIED on DialogueMenu. Field Inventory's Bench uses menuObj, GetMember
	// and Invoke. Walk only the live AS3 display list, never response handlers.
	using Value = Scaleform::GFx::Value;

	Value Member(const Value& object, const char* name)
	{
		Value result;
		if (object.IsObject()) {
			object.GetMember(name, &result);
		}
		return result;
	}

	void Labels(Value& node, const std::string& path, int depth, int& budget, int& found)
	{
		if (!node.IsObject() || budget <= 0 || depth > 14) return;
		--budget;
		const auto visible = Member(node, "visible");
		if (visible.IsBoolean() && !visible.GetBoolean()) return;
		const auto label = Member(node, "text");
		if (label.IsString() && label.GetString() && *label.GetString()) {
			std::string text{ label.GetString() };
			for (auto& ch : text) {
				if (ch == '\n' || ch == '\r') ch = ' ';
			}
			REX::INFO("Deck probe choice field {} = {}", path, text);
			++found;
		}
		const auto n = Member(node, "numChildren");
		const double count = n.IsInt() ? static_cast<double>(n.GetInt()) :
		                     n.IsUInt() ? static_cast<double>(n.GetUInt()) :
		                     n.IsNumber() ? n.GetNumber() : 0.0;
		for (int i = 0; i < count && i < 128 && budget > 0; ++i) {
			Value index{ i }, child;
			if (node.Invoke("getChildAt", &child, &index, 1)) {
				Labels(child, path + "/" + std::to_string(i), depth + 1, budget, found);
			}
		}
	}

	void Snapshot(const char* phase, bool choices)
	{
		const auto menus = RE::UI::GetSingleton();
		std::string names;
		if (menus) {
			for (const auto& item : menus->menuStack) {
				if (item && item->menuName.c_str()) {
					names += " ";
					names += item->menuName.c_str();
				}
			}
		}
		REX::INFO("Deck probe {} {} {} focus={} menus:{}", sequence, diagnostic.Name(),
			phase, Valid() && ui->HasFocus(view), names.empty() ? " (none)" : names);
		if (!choices) return;
		int budget = 512, found = 0;
		if (menus && loaded && menus->GetMenuOpen("DialogueMenu")) {
			if (auto menu = menus->GetMenu("DialogueMenu")) {
				Labels(menu->menuObj, "root", 0, budget, found);
			}
		}
		REX::INFO("Deck probe {} {} choices: {} fields, {}", sequence, phase, found,
			found ? "compare with screen" : "unavailable");
	}

	bool TakeFocus()
	{
		if (!diagnostic.active) return ui->Focus(view, false);
		Snapshot("before", true);
		if (diagnostic.mode == 2) {
			if (!PRISMA_UI_API::HasPrismaCapability(PRISMA_UI_API::PrismaCapability::InputRegions)) {
				REX::INFO("Deck probe FocusOverlay unsupported");
				return false;
			}
			return ui->FocusOverlay(view, false, false);
		}
		return ui->Focus(view, false, diagnostic.mode == 1);
	}

	void Close()
	{
		if (diagnostic.active) {
			Snapshot("closing", false);
			diagnostic.active = false;
			released = Clock::now();
		}
		holdMovement = false;
		trial.Close();
		if (Valid()) {
			if (ui->HasFocus(view)) {
				ui->Unfocus(view);
			}
			ui->Hide(view);
			ui->InteropCall(view, "hideDeck", "");
		}
	}

	// Read the display tree on a game task after the menu stack has settled.
	void AfterRelease()
	{
		if (released == Clock::time_point{} || Clock::now() - released < std::chrono::milliseconds(400)) return;
		released = {};
		F4SE::GetTaskInterface()->AddTask([id = sequence]() {
			const std::scoped_lock lock{ state };
			if (id == sequence && loaded) Snapshot("after", true);
		});
	}

	Deck::Context Inspect(bool testing = false)
	{
		const auto menus = RE::UI::GetSingleton();
		const auto player = RE::PlayerCharacter::GetSingleton();
		Deck::Context context;
		if (!menus || !player || (!loaded && !(driver && player->GetParentCell()))) {
			context.invalid = true;
			return context;
		}
		context.dead = player->IsDead(false);
		testing |= diagnostic.active;
		const bool dialogue = menus->GetMenuOpen("DialogueMenu");
		context.dialogue = dialogue && !testing;
		if (testing && !dialogue) {
			REX::INFO("Deck probe DialogueMenu disappeared");
			context.invalid = true;
			return context;
		}
		context.menu = menus->GameIsPaused() || menus->GetMenuOpen("PipboyMenu");
		// UNVERIFIED. Same stack and names as Console Bridge Probe and Field Inventory.
		for (const auto& menu : menus->menuStack) {
			if (menu && menu->menuName.c_str() && Deck::Blocks(menu->menuName.c_str(), testing)) {
				context.menu = true;
				break;
			}
		}
		if (!driver) {
			context.invalid = !Valid();
			if (!context.invalid) {
				context.menu |= ui->IsAnyPanelVisible(view);
				const auto now = Clock::now();
				if (trial.waiting) {
					context.timedOut = now - requested > std::chrono::seconds(3);
				} else if (trial.count) {
					const bool owns = ui->HasFocus(view);
					context.lostFocus = focus.Lost(owns, now - focused);
					if (testing) {
						if (!sampled && owns) {
							Snapshot("during", false);
							sampled = true;
						}
						context.timedOut = now - focused > std::chrono::seconds(15);
					}
				}
			}
		}
		return context;
	}

	bool Interrupted()
	{
		if (trial.count) {
			const auto reason = Inspect().Reason();
			if (!reason.empty()) {
				REX::INFO("Deck closed on {}, active=false", reason);
				Close();
				return true;
			}
		}
		return false;
	}

	void Present()
	{
		const auto json = trial.Page();
		REX::INFO("Deck node {}", json);
		if (driver) {
			holdMovement = true;
		} else {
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
		if (Interrupted()) {
			return;
		}

		const int previous = trial.count;
		if (!trial.waiting && trial.Message("escape") == text) {
			escape.Page(Clock::now());
			REX::INFO("Deck closed on Escape (page)");
			Close();
			return;
		}
		// No selection, line changes or refocus while inspecting a native prompt.
		if (diagnostic.active && trial.Message("shown") != text && trial.Message("leave") != text) return;
		const auto event = trial.Receive(text);
		switch (event) {
		case Deck::Event::focus:
			if (Clock::now() - requested > std::chrono::seconds(3) ||
				ui->HasAnyActiveFocus() || ui->IsAnyPanelVisible(view)) {
				Close();
				return;
			}
			focused = Clock::now();
			focus = {};
			ui->Show(view);
			holdMovement = true;
			if (!TakeFocus()) {
				Close();
				REX::INFO("Deck focus failed, stock controls retained");
			} else if (diagnostic.active) {
				Snapshot("requested", false);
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
				!command.empty() && Inspect().Reason().empty()) {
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
		if (trial.count && key == 115) {
			Action(trial.Message("leave").c_str(), nullptr);
			return;
		}
		if (const int size = launch.Size(key)) {
			if (trial.count) {
				Close();
				REX::INFO("Deck cancelled, active=false");
				return;
			}
			const auto menus = RE::UI::GetSingleton();
			const bool testing = diagnostic.enabled && menus &&
				diagnostic.Allow(menus->GetMenuOpen("DialogueMenu"), driver);
			if (Inspect(testing).Reason().empty() && trial.Start(size, true, ready && Valid(), driver)) {
				if (testing) {
					diagnostic.Begin();
					++sequence;
					sampled = false;
				}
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

	// Site Markers uses this receiver even when no buttons arrive. Do not
	// hold our lock across another plugin's input hook or the game's handler.
	struct MenuInput
	{
		static void Hook(RE::BSInputEventReceiver* receiver, const RE::InputEvent* queue)
		{
			unsigned cancel{};
			{
				const std::scoped_lock lock{ state };
				AfterRelease();
				Interrupted();
			}
			Deck::ForwardInput(const_cast<RE::InputEvent*>(queue), [&](RE::InputEvent& input) {
				const auto button = input.As<RE::ButtonEvent>();
				if (!button || button->device != RE::INPUT_DEVICE::kKeyboard || button->idCode != 27) {
					return false;
				}
				const std::scoped_lock lock{ state };
				const bool active = trial.count && !trial.waiting;
				if (active) {
					cancel = trial.token;
				}
				const bool omit = escape.Filter(button->QJustPressed(), button->QPressed(), active, Clock::now());
				return omit || (active && diagnostic.active);
			}, [&](RE::InputEvent* first) { original(receiver, first); });

			const std::scoped_lock lock{ state };
			if (cancel && trial.count && cancel == trial.token) {
				REX::INFO("Deck closed on Escape (input)");
				Close();
			} else {
				Interrupted();
			}
		}

		static inline REL::Relocation<decltype(&Hook)> original;
	};

	// UNVERIFIED. Site Markers Withheld<0> and Console Bridge PlayerInput
	// chain PlayerControls slot 0. Preserve the original queue for other receivers.
	struct MovementInput
	{
		static void Hook(RE::BSInputEventReceiver* receiver, const RE::InputEvent* queue)
		{
			if (!holdMovement.load()) {
				original(receiver, queue);
				return;
			}
			Deck::NeutralMovement neutral;
			Deck::ForwardInput(const_cast<RE::InputEvent*>(queue), [&](RE::InputEvent& event) {
				auto* button = event.As<RE::ButtonEvent>();
				if (!button || !button->QPressed()) {
					return false;
				}
				const auto name = button->strUserEvent.c_str();
				const std::string_view action = name ? name : "";
				const int key = button->device == RE::INPUT_DEVICE::kKeyboard ? button->idCode : 0;
				if (Deck::Movement(key, action)) {
					// Also stop a direction already held when the view opened.
					neutral.Hold(button->value);
				}
				return key == 32 || action == "Jump" || action == "Sprint" || action == "Auto-Move";
			}, [&](RE::InputEvent* first) { original(receiver, first); });
		}

		static inline REL::Relocation<decltype(&Hook)> original;
	};

	// Observe only, like Field Inventory's KeyHandler. Never consume stock inputs.
	class Keys final : public RE::BSInputEventUser
	{
		bool ShouldHandleEvent(const RE::InputEvent* event) override
		{
			const auto button = event ? event->As<RE::ButtonEvent>() : nullptr;
			if (button && button->device == RE::INPUT_DEVICE::kKeyboard && button->QJustPressed()) {
				const int key = button->idCode;
				if (launch.Size(key) || key == 115 || (driver && key >= 112 && key <= 114)) {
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
					// UNVERIFIED. Site Markers installs MenuInput on slot 0.
					REL::Relocation<std::uintptr_t> table{ RE::VTABLE::MenuControls[0] };
					MenuInput::original = reinterpret_cast<const std::uintptr_t*>(table.address())[0];
					table.write_vfunc(0, MenuInput::Hook);
					// UNVERIFIED. Save the previous entry before publishing our hook.
					REL::Relocation<std::uintptr_t> movement{ RE::VTABLE::PlayerControls[0] };
					MovementInput::original = reinterpret_cast<const std::uintptr_t*>(movement.address())[0];
					movement.write_vfunc(0, MovementInput::Hook);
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
	launch.seven = static_cast<int>(REX::W32::GetPrivateProfileIntA("Test", "iSevenKey", 219, ini));
	launch.fourteen = static_cast<int>(REX::W32::GetPrivateProfileIntA("Test", "iFourteenKey", 221, ini));
	driver = REX::W32::GetPrivateProfileIntA("Test", "bDriver", 0, ini) != 0;
	diagnostic.enabled = !driver && REX::W32::GetPrivateProfileIntA("Test", "bDialogueProbe", 0, ini) == 1;
	diagnostic.setting = REX::W32::GetPrivateProfileIntA("Test", "iFocusMode", 0, ini);
	probe = REX::W32::GetPrivateProfileIntA("Test", "bCountCaps", 0, ini) != 0;
	if (!F4SE::GetMessagingInterface()->RegisterListener(Message)) {
		REX::ERROR("Deck listener unavailable, stock controls retained");
	}
	return true;
}
