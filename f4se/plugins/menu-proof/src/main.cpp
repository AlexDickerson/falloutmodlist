// Runs the game's container and vendor menus hidden behind a page, to learn whether that is safe. See README.md.

#include "GameThread.h"
#include "Startup.h"

#include <chrono>
#include <filesystem>
#include <fstream>
#include <sstream>

// The PrismaUI header brings in Windows.h. Without this its ERROR macro breaks REX::ERROR.
#define NOGDI
#include "PrismaUI_F4_API.h"

namespace
{
	using Clock = std::chrono::steady_clock;

	constexpr const char* PAGE{ "MenuProof/index.html" };
	// PrismaUI closes the vendor menu as a page gets the keyboard. A message to close within this time is not the player's.
	constexpr auto GUARD = std::chrono::milliseconds(500);

	PRISMA_UI_API::IVPrismaUI11* prisma{ nullptr };
	PrismaView                   view{ 0 };
	bool                         pageReady{ false };
	std::string                  shown;  // the menu behind the page
	Clock::time_point            guardedUntil;

	std::filesystem::path File(const char* a_name)
	{
		const auto folder = Startup::LogFolder();
		return folder ? *folder / Startup::CopyFolder() / a_name : std::filesystem::path{};
	}

	RE::ContainerMenuBase* Menu()
	{
		const auto ui = RE::UI::GetSingleton();
		return ui && !shown.empty() ? static_cast<RE::ContainerMenuBase*>(ui->GetMenu(shown.c_str()).get()) : nullptr;
	}
	RE::BarterMenu* Barter() { return shown == "BarterMenu" ? static_cast<RE::BarterMenu*>(Menu()) : nullptr; }

	template <class T>
	struct Messages
	{
		static RE::UI_MESSAGE_RESULTS Hook(T* a_menu, RE::UIMessage& a_message)
		{
			const auto type = a_message.type.underlying();
			if (type == 1 || type == 3 || type == 4) {
				const bool guarded = type == 3 && Clock::now() < guardedUntil;
				REX::INFO("{}: message {}{}", T::MENU_NAME, type, guarded ? ", ignored" : "");
				if (guarded) {
					return RE::UI_MESSAGE_RESULTS::kIgnore;
				}
			}
			return original(a_menu, a_message);
		}
		static void Install()
		{
			REL::Relocation<std::uintptr_t> vtable{ T::VTABLE[0] };
			original = vtable.write_vfunc(3, Hook);
		}
		static inline REL::Relocation<decltype(Hook)> original;
	};

	void LogState()
	{
		const auto ui = RE::UI::GetSingleton();
		const auto menu = Menu();
		REX::INFO("state: container {}, barter {}, dialogue {}, message box {}, paused {}, focus {}", ui->GetMenuOpen("ContainerMenu"), ui->GetMenuOpen("BarterMenu"),
			ui->GetMenuOpen("DialogueMenu"), ui->GetMenuOpen("MessageBoxMenu"), ui->GameIsPaused(), prisma->HasFocus(view));
		if (!menu) {
			return;
		}
		REX::INFO("state: mode {}, suppressed {}, player rows {}, container rows {}", menu->menuMode.underlying(), menu->suppressed, menu->playerInv.stackedEntries.size(), menu->containerInv.stackedEntries.size());
		if (const auto barter = Barter()) {
			REX::INFO("state: caps owed {}, confirming {}", barter->GetCapsOwedByPlayer(), barter->confirmingTrade);
		} else {
			REX::INFO("state: stolen value {}", static_cast<RE::ContainerMenu*>(menu)->valueStolenFromContainer);
		}
	}

	void LogList(RE::ContainerMenuBase& a_menu, const RE::InventoryUserUIInterface& a_inventory, bool a_container, const char* a_name)
	{
		const auto items = RE::BGSInventoryInterface::GetSingleton();
		REX::INFO("list {}: {} rows", a_name, a_inventory.stackedEntries.size());
		for (std::uint32_t n = 0; n < a_inventory.stackedEntries.size(); ++n) {
			const auto& entry = a_inventory.stackedEntries[n];
			const auto  item = items->RequestInventoryItem(entry.invHandle.id);
			if (!item || !item->object || entry.stackIndex.size() == 0) {
				REX::INFO("  {}: nothing", n);
				continue;
			}
			std::uint32_t count = 0;
			std::uint32_t at = 0;
			for (auto stack = item->stackData.get(); stack; stack = stack->nextStack.get(), ++at) {
				for (const auto index : entry.stackIndex) {
					count += index == at ? stack->count : 0;
				}
			}
			const auto name = item->GetDisplayFullName(entry.stackIndex[0]);
			REX::INFO("  {}: {:08X} {} x{}, value {}", n, item->object->GetFormID(), name ? name : "", count, a_menu.GetItemValue(n, a_container));
		}
	}

	void Run(const std::string& a_line)
	{
		std::istringstream words{ a_line };
		std::string        verb, side;
		std::uint32_t      row = 0, count = 1;
		words >> verb;
		REX::INFO("> {}", a_line);
		const auto menu = Menu();
		const auto barter = Barter();
		if (verb == "state") {
			LogState();
			return;
		}
		if (!menu) {
			REX::INFO("no menu is open");
			return;
		}
		if (verb == "list") {
			LogList(*menu, menu->playerInv, false, "player");
			LogList(*menu, menu->containerInv, true, "container");
			if (barter) {
				LogList(*menu, barter->playerTentativeInv, false, "buying");
				LogList(*menu, barter->containerTentativeInv, true, "selling");
			}
		} else if (verb == "move" && words >> row >> count >> side) {
			const bool container = side == "container";
			// A vendor's lists go on with what is already in the trade.
			if (!barter && row >= (container ? menu->containerInv : menu->playerInv).stackedEntries.size()) {
				REX::INFO("no such row");
				return;
			}
			menu->DoItemTransfer(row, count, container);
		} else if (verb == "equip" && words >> row >> side) {
			menu->ToggleItemEquipped(row, side == "container");
		} else if (verb == "takeall" && !barter) {
			static_cast<RE::ContainerMenu*>(menu)->TakeAllItems();
		} else if (verb == "accept" && barter) {
			barter->CompleteTrade();
		} else if (verb == "clear" && barter) {
			barter->ClearTradingData();
		} else if (verb == "close") {
			guardedUntil = {};
			RE::UIMessageQueue::GetSingleton()->AddMessage(shown.c_str(), RE::UI_MESSAGE_TYPE::kHide);
		} else {
			REX::INFO("unknown command");
		}
		REX::INFO("done");
	}

	void Poll(const char*, void*)
	{
		const auto path = File("MenuProof.txt");
		std::string line;
		{
			std::ifstream file{ path };
			if (!file || !std::getline(file, line)) {
				return;
			}
		}
		std::error_code error;
		std::filesystem::remove(path, error);
		if (line.ends_with('\r')) {
			line.pop_back();
		}
		GameThread::Check("command");
		Run(line);
	}

	void Open(void*)
	{
		GameThread::Check("open");
		if (!Menu() || !pageReady || !prisma->IsValid(view)) {
			REX::INFO("not opened: menu {}, page ready {}", Menu() != nullptr, pageReady);
			return;
		}
		std::error_code error;
		const bool      plain = std::filesystem::exists(File("MenuProof-plain.txt"), error);
		guardedUntil = plain ? Clock::time_point{} : Clock::now() + GUARD;
		const bool hidden = prisma->SuppressVanillaMenu(shown.c_str(), true);
		prisma->Show(view);
		const bool focused = prisma->Focus(view, true);
		prisma->InteropCall(view, "showText", shown.c_str());
		REX::INFO("opened over {}: hidden {}, focus {}, guard {}", shown, hidden, focused, !plain);
		LogState();
	}

	void OnPageReady(PrismaView a_view)
	{
		prisma->RegisterConsoleCallback(a_view, [](PrismaView, PRISMA_UI_API::ConsoleMessageLevel, const char* a_message) {
			REX::INFO("page: {}", a_message ? a_message : "");
		});
		prisma->BindGameThreadUIEvent(a_view, "gamePoll", Poll, nullptr);
		pageReady = true;
		REX::INFO("page ready");
	}

	void EnsureView(void*)
	{
		if (view && prisma->IsValid(view)) {
			return;
		}
		pageReady = false;
		view = prisma->CreateView(PAGE, OnPageReady);
		if (!view) {
			REX::ERROR("PrismaUI could not load {}", PAGE);
			return;
		}
		prisma->SetViewRole(view, PRISMA_UI_API::ViewRole::kPanel);
		prisma->SetViewOwnsEscape(view, true);
		prisma->Hide(view);
	}

	class MenuSink : public RE::BSTEventSink<RE::MenuOpenCloseEvent>
	{
	public:
		RE::BSEventNotifyControl ProcessEvent(const RE::MenuOpenCloseEvent& a_event, RE::BSTEventSource<RE::MenuOpenCloseEvent>*) override
		{
			const std::string name = a_event.menuName.c_str();
			REX::INFO("menu {} {}", name, a_event.opening ? "opens" : "closes");
			// Test copies go from the main menu straight to a place, without a new game or a save.
			if (name == "LoadingMenu" && !a_event.opening) {
				prisma->DispatchToGameThread(EnsureView, nullptr);
			}
			if (name != "ContainerMenu" && name != "BarterMenu") {
				return RE::BSEventNotifyControl::kContinue;
			}
			if (a_event.opening) {
				shown = name;
				if (!prisma->DispatchToGameThread(Open, nullptr)) {
					REX::ERROR("PrismaUI did not take the task");
				}
			} else if (shown == name) {
				shown.clear();
				prisma->SuppressVanillaMenu(name.c_str(), false);
				prisma->Unfocus(view);
				prisma->Hide(view);
			}
			return RE::BSEventNotifyControl::kContinue;
		}
	};

	void OnMessage(F4SE::MessagingInterface::Message* a_message)
	{
		if (a_message->type == F4SE::MessagingInterface::kGameDataReady && a_message->data) {
			prisma = PRISMA_UI_API::RequestPluginAPI<PRISMA_UI_API::IVPrismaUI11>();
			const auto ui = RE::UI::GetSingleton();
			if (!prisma || !ui) {
				REX::ERROR("PrismaUI is missing or too old");
				return;
			}
			Messages<RE::ContainerMenu>::Install();
			Messages<RE::BarterMenu>::Install();
			Messages<RE::DialogueMenu>::Install();
			static MenuSink sink;
			ui->RegisterSink(&sink);
			REX::INFO("ready");
		}
	}
}

// F4SE 0.6.23 loads a plugin only if it exports F4SEPlugin_Query as well as F4SEPlugin_Load.
F4SE_PLUGIN_QUERY(const F4SE::QueryInterface* a_f4se, F4SE::PluginInfo* a_info)
{
	a_info->infoVersion = F4SE::PluginInfo::kVersion;
	a_info->name = "MenuProof";
	a_info->version = 1;
	return !a_f4se->IsEditor() && a_f4se->RuntimeVersion() == F4SE::RUNTIME_1_10_163;
}

F4SE_PLUGIN_LOAD(const F4SE::LoadInterface* a_f4se)
{
	if (a_f4se->IsEditor() || a_f4se->RuntimeVersion() != F4SE::RUNTIME_1_10_163) {
		return false;
	}
	Startup::Init(a_f4se);
	F4SE::GetMessagingInterface()->RegisterListener(OnMessage);
	return true;
}
