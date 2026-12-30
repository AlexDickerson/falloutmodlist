#include "Transfer.h"

#include "Figure.h"
#include "Items.h"
#include "Json.h"

#include <ItemCardRowsAPI.h>

#include <charconv>
#include <chrono>
#include <cmath>
#include <optional>
#include <utility>
#include <vector>

// The PrismaUI header brings in Windows.h. Without this its ERROR macro breaks REX::ERROR.
#define NOGDI
#include "PrismaUI_F4_API.h"

namespace
{
	using Clock = std::chrono::steady_clock;
	using Entry = RE::InventoryUserUIInterfaceEntry;
	using Stack = RE::BGSInventoryItem::Stack;

	// PrismaUI closes the vendor menu as a page gets the keyboard. A message to close it within this time is from there.
	constexpr auto GUARD = std::chrono::milliseconds(500);

	// ContainerMenuBase::menuMode, as far as it is known.
	enum Mode : std::uint32_t
	{
		kSteal = 1,
		kPickpocket = 2,
		kCompanion = 3,
		kStealToo = 8
	};

	// One line on the page.
	struct Row
	{
		RE::TESBoundObject* object;
		const Stack*        stack;  // the first of the entry; only compared, never read later
		std::uint32_t       count;
		bool                container;  // the side it is on
		bool                moved;      // part of a trade that isn't closed yet
	};

	Transfer::Panel        panel{};
	bool                   containers{ true };
	bool                   vendors{ true };
	std::string            shown;  // the game's menu behind the page, empty for none
	Clock::time_point      guardedUntil;
	std::vector<Row>       rows;
	std::uint32_t          listNumber{ 0 };
	bool                   covered{ false };  // a message box is open, and the page is away for it
	bool                   sending{ false };
	ItemCardRows::FireRate fireRate{ nullptr };

	RE::ContainerMenuBase* Menu()
	{
		const auto ui = RE::UI::GetSingleton();
		return ui && !shown.empty() ? static_cast<RE::ContainerMenuBase*>(ui->GetMenu(shown.c_str()).get()) : nullptr;
	}
	RE::BarterMenu* Barter() { return shown == RE::BarterMenu::MENU_NAME ? static_cast<RE::BarterMenu*>(Menu()) : nullptr; }

	// What the vendor can pay. The game keeps it in one place while the menu is open.
	std::int64_t VendorCaps()
	{
		static const REL::Relocation<RE::TESObjectREFR**> purse{ REL::ID(1276194) };
		return *purse ? (*purse)->GetGoldAmount() : 0;
	}

	// Positive if the player pays.
	std::int32_t Owed(RE::BarterMenu& a_menu) { return static_cast<std::int32_t>(a_menu.GetCapsOwedByPlayer()); }

	// What the player could invest with this vendor now, 0 without the perk for it.
	std::uint32_t Investment(RE::BarterMenu& a_menu)
	{
		using func_t = std::uint32_t (*)(RE::BarterMenu*);
		static const REL::Relocation<func_t> func{ REL::ID(1456483) };
		return func(&a_menu);
	}
	void Invest(RE::BarterMenu& a_menu, std::uint32_t a_caps)
	{
		using func_t = void (*)(RE::BarterMenu*, std::uint32_t);
		static const REL::Relocation<func_t> func{ REL::ID(497671) };
		func(&a_menu, a_caps);
	}

	template <class F>
	void ForStacks(const Entry& a_entry, const RE::BGSInventoryItem& a_item, F a_use)
	{
		std::uint32_t id = 0;
		for (auto stack = a_item.stackData.get(); stack; stack = stack->nextStack.get(), ++id) {
			for (const auto index : a_entry.stackIndex) {
				if (index == id) {
					a_use(id, *stack);
				}
			}
		}
	}

	// How many of an entry are in the trade. The game leaves the stacks as they are until the trade is closed.
	std::uint32_t InTrade(const RE::BarterMenu& a_menu, const Entry& a_entry)
	{
		// The library calls the key a pointer to the item's handle. In the game it is the handle's number itself.
		using Trades = RE::BSTHashMap<std::uint32_t, RE::BarterMenu::ItemBarterData*>;
		static_assert(sizeof(Trades) == sizeof(a_menu.barteredItems));
		std::uint32_t count = 0;
		for (const auto& [handle, trade] : reinterpret_cast<const Trades&>(a_menu.barteredItems)) {
			if (!trade || handle != a_entry.invHandle.id) {
				continue;
			}
			for (const auto& [stack, amount] : trade->stackQuantityMap) {
				for (const auto index : a_entry.stackIndex) {
					count += index == stack ? static_cast<std::uint32_t>(std::abs(amount)) : 0;
				}
			}
		}
		return count;
	}

	// Calls a_use(index, entry, moved) for every entry of one side. The index is the one that the menu's functions take:
	// with a vendor, what is already in the trade comes first.
	template <class F>
	void ForEntries(RE::ContainerMenuBase& a_menu, bool a_container, F a_use)
	{
		std::uint32_t index = 0;
		const auto    all = [&](const RE::InventoryUserUIInterface& a_list, bool a_moved) {
            for (const auto& entry : a_list.stackedEntries) {
                a_use(index++, entry, a_moved);
            }
		};
		if (const auto barter = Barter()) {
			all(a_container ? barter->containerTentativeInv : barter->playerTentativeInv, true);
		}
		all(a_container ? a_menu.containerInv : a_menu.playerInv, false);
	}

	// The game's chance to steal or plant one of an item, as its own menu shows it.
	std::uint32_t PickpocketChance(RE::PlayerCharacter& a_player, RE::Actor& a_target, RE::TESBoundObject& a_object, std::int32_t a_value, float a_weight, bool a_placing)
	{
		const auto values = RE::ActorValue::GetSingleton();
		return RE::AIFormulas::ComputePickpocketSuccess(a_player.GetActorValue(*values->agility), a_target.GetActorValue(*values->perception),
			std::max(a_value, 1), a_weight, &a_player, &a_target, &a_object, a_placing);
	}

	void AppendSide(std::string& a_json, RE::ContainerMenuBase& a_menu, bool a_container, const Items::Writer& a_writer, RE::PlayerCharacter& a_player, RE::Actor* a_victim)
	{
		const auto barter = Barter();
		const auto all = RE::BGSInventoryInterface::GetSingleton();
		ForEntries(a_menu, a_container, [&](std::uint32_t a_index, const Entry& a_entry, bool a_moved) {
			const auto found = all->RequestInventoryItem(a_entry.invHandle.id);
			if (!found || !found->object) {
				return;
			}
			auto&         item = const_cast<RE::BGSInventoryItem&>(*found);
			std::uint32_t count = 0;
			std::uint32_t firstID = 0;
			const Stack*  first = nullptr;
			ForStacks(a_entry, item, [&](std::uint32_t a_id, const Stack& a_stack) {
				count += a_stack.GetCount();
				if (!first) {
					first = &a_stack;
					firstID = a_id;
				}
			});
			if (barter) {
				const auto trade = InTrade(*barter, a_entry);
				count = a_moved ? trade : count - std::min(count, trade);
			}
			const auto text = first && count > 0 ? a_writer.Describe(item, firstID, *first) : std::string{};
			if (text.empty()) {
				return;
			}
			const auto instance = item.GetInstanceData(firstID);
			const auto value = a_menu.GetItemValue(a_index, a_container);
			// The text has a count and a value of its own. Of two fields with one name, the page takes the later one.
			a_json += std::format("{}{},\"side\":\"{}\",\"count\":{},\"value\":{}", a_json.empty() ? "{" : ",{", text, a_container ? "them" : "you", count, value);
			if (a_moved) {
				a_json += ",\"moved\":true,\"equipped\":false";
			}
			if (fireRate && item.object->As<RE::TESObjectWEAP>()) {
				const auto rate = fireRate(item.object, instance);
				a_json += std::format(",\"rate\":{:.0f}", std::isfinite(rate) ? rate : 0.0F);
			}
			if (a_victim) {
				a_json += std::format(",\"chance\":{}", PickpocketChance(a_player, *a_victim, *item.object, static_cast<std::int32_t>(value), RE::TESWeightForm::GetFormWeight(item.object, instance), !a_container));
			}
			a_json += '}';
			rows.push_back({ item.object, first, count, a_container, a_moved });
		});
	}

	void Send()
	{
		const auto menu = Menu();
		const auto player = RE::PlayerCharacter::GetSingleton();
		const auto view = panel.view();
		if (!menu || !player || !player->inventoryList || !view || covered) {
			return;
		}
		const auto start = Clock::now();
		// The game marks a list that it will build again. Until then its entries can be wrong.
		if (menu->playerInv.entriesInvalid) {
			menu->UpdateList(false);
		}
		if (menu->containerInv.entriesInvalid) {
			menu->UpdateList(true);
		}

		const auto barter = Barter();
		const auto owner = menu->containerRef.get();
		const auto actor = owner ? owner->As<RE::Actor>() : nullptr;
		const auto mode = menu->menuMode.underlying();
		const auto kind = barter ? "vendor" : mode == kPickpocket ? "pickpocket" : mode == kSteal || mode == kStealToo ? "steal" : mode == kCompanion ? "companion" : "container";
		const auto vendor = barter ? barter->vendorActor.get() : RE::NiPointer<RE::TESObjectREFR>{};
		const auto named = vendor ? vendor.get() : owner.get();
		const auto name = named ? named->GetDisplayFullName() : nullptr;

		rows.clear();
		++listNumber;
		std::string items;
		{
			const Items::Writer      writer{ *player };
			const RE::BSAutoReadLock lock{ player->inventoryList->rwLock };
			AppendSide(items, *menu, false, writer, *player, mode == kPickpocket ? actor : nullptr);
		}
		{
			const Items::Writer               writer{ *player };
			const auto                        other = menu->containerInv.inventoryRef.get();
			std::optional<RE::BSAutoReadLock> lock;
			if (other && other->inventoryList) {
				lock.emplace(other->inventoryList->rwLock);
			}
			AppendSide(items, *menu, true, writer, *player, mode == kPickpocket ? actor : nullptr);
		}

		std::vector<Items::Row> aid;
		for (const auto& row : rows) {
			aid.push_back({ row.object, row.stack });
		}
		std::string theirs;
		if (barter) {
			theirs = std::format("\"caps\":{}", VendorCaps());
		} else if (mode == kCompanion && actor) {
			theirs = std::format("\"weight\":{},\"capacity\":{}", actor->GetWeightInContainer(), actor->GetMaxCarryWeight());
		}
		const auto calendar = RE::Calendar::GetSingleton();
		const auto color = panel.color();
		const auto confirm = RE::GetINISetting("uConfirmContainerTakeAllMinimumItems:Interface");
		const auto json = std::format("{{\"list\":{},\"kind\":\"{}\",\"title\":{},\"place\":{},\"hour\":{:.3f},\"color\":[{},{},{}],\"weight\":{},\"capacity\":{},\"caps\":{},"
									  "\"owed\":{},\"invest\":{},\"askFrom\":{},\"theirs\":{{{}}},\"effects\":{{{}}},\"items\":[{}]}}",
			listNumber, kind, JsonText(name ? name : ""), JsonText(panel.place(*player)), calendar && calendar->gameHour ? calendar->gameHour->GetValue() : 0.0F, color[0], color[1], color[2],
			player->GetWeightInContainer(), player->GetMaxCarryWeight(), player->GetGoldAmount(), barter ? Owed(*barter) : 0, barter ? Investment(*barter) : 0,
			confirm ? confirm->GetUInt() : 0, theirs, Items::AidEffects(aid, *player), items);
		panel.prisma->InteropCall(view, "showTransfer", json.c_str());
		REX::INFO("transfer list {}: {}, mode {}, {} rows, {} bytes, {} ms", listNumber, kind, mode, rows.size(), json.size(),
			std::chrono::duration_cast<std::chrono::milliseconds>(Clock::now() - start).count());
	}

	// After what is running now, and once for any number of changes.
	void SendSoon()
	{
		if (!std::exchange(sending, true) && !panel.prisma->DispatchToGameThread([](void*) { sending = false; Send(); }, nullptr)) {
			sending = false;
		}
	}

	// Where the row is in the menu's lists now.
	std::optional<std::uint32_t> Find(RE::ContainerMenuBase& a_menu, const Row& a_row)
	{
		std::optional<std::uint32_t> out;
		const auto                   all = RE::BGSInventoryInterface::GetSingleton();
		ForEntries(a_menu, a_row.container, [&](std::uint32_t a_index, const Entry& a_entry, bool a_moved) {
			const auto item = !out && a_moved == a_row.moved ? all->RequestInventoryItem(a_entry.invHandle.id) : nullptr;
			if (item && item->object == a_row.object) {
				ForStacks(a_entry, *item, [&](std::uint32_t, const Stack& a_stack) {
					if (&a_stack == a_row.stack) {
						out = a_index;
					}
				});
			}
		});
		return out;
	}

	// The numbers in "list a b" or "list a,b,c". Empty if the list isn't the one the page got last.
	std::vector<std::uint32_t> Numbers(const char* a_text)
	{
		std::vector<std::uint32_t> out;
		const std::string_view     text{ a_text ? a_text : "" };
		for (auto at = text.data(); at < text.data() + text.size();) {
			std::uint32_t number = 0;
			const auto    read = std::from_chars(at, text.data() + text.size(), number);
			if (read.ec != std::errc{}) {
				return {};
			}
			out.push_back(number);
			at = read.ptr + 1;
		}
		if (out.empty() || out.front() != listNumber) {
			SendSoon();
			return {};
		}
		out.erase(out.begin());
		return out;
	}

	void Move(RE::ContainerMenuBase& a_menu, const Row& a_row, std::uint32_t a_count)
	{
		if (a_row.container ? a_menu.containerInv.entriesInvalid : a_menu.playerInv.entriesInvalid) {
			a_menu.UpdateList(a_row.container);
		}
		const auto index = Find(a_menu, a_row);
		const auto count = std::min(a_count, a_row.count);
		if (!index || count == 0) {
			REX::INFO("transfer: {:08X} is not there any more", a_row.object->GetFormID());
			return;
		}
		REX::INFO("transfer: {} of {:08X} {} the other side, row {}", count, a_row.object->GetFormID(), a_row.container ? "from" : "to", *index);
		a_menu.DoItemTransfer(*index, count, a_row.container);
	}

	void OnMove(const char* a_text, void*)
	{
		const auto menu = Menu();
		const auto numbers = Numbers(a_text);
		if (menu && numbers.size() == 2 && numbers[0] < rows.size()) {
			Move(*menu, rows[numbers[0]], numbers[1]);
			SendSoon();
		}
	}

	void OnMoveMany(const char* a_text, void*)
	{
		const auto menu = Menu();
		const auto numbers = Numbers(a_text);
		const auto old = rows;
		for (const auto number : numbers) {
			// Not a vendor's: a trade is put together piece by piece.
			if (menu && !Barter() && number < old.size()) {
				Move(*menu, old[number], old[number].count);
			}
		}
		SendSoon();
	}

	void OnEquip(const char* a_text, void*)
	{
		const auto menu = Menu();
		const auto numbers = Numbers(a_text);
		if (menu && !Barter() && numbers.size() == 1 && numbers[0] < rows.size()) {
			const auto row = rows[numbers[0]];
			if (const auto index = Find(*menu, row)) {
				// Asked here as well, because the first test in the game equipped a gun without the slots being asked.
				const auto entry = row.container ? nullptr : menu->GetInventoryItemByListIndex(false, *index);
				const auto item = entry && !entry->stackIndex.empty() ? RE::BGSInventoryInterface::GetSingleton()->RequestInventoryItem(entry->invHandle.id) : nullptr;
				if (const auto reason = item ? panel.refuses(*item, entry->stackIndex[0]) : nullptr) {
					panel.prisma->InteropCall(panel.view(), "showRefusal", reason);
					return;
				}
				REX::INFO("transfer: equip {:08X}, row {}", row.object->GetFormID(), *index);
				menu->ToggleItemEquipped(*index, row.container);
			}
			SendSoon();
		}
	}

	// The page wants to show an armor worn by the player. No models if the item itself is to be shown.
	void OnFigure(const char* a_text, void*)
	{
		const auto menu = Menu();
		const auto player = RE::PlayerCharacter::GetSingleton();
		const auto numbers = Numbers(a_text);
		if (!menu || !player || !player->inventoryList || Barter() || numbers.size() != 1 || numbers[0] >= rows.size()) {
			return;
		}
		constexpr RE::TESFormID POWER_ARMOR{ 0x0004D8A1 };  // the keyword ArmorTypePower, Fallout4.esm

		const auto  row = rows[numbers[0]];
		const auto  armor = row.object->As<RE::TESObjectARMO>();
		const auto  index = armor && !armor->HasKeywordID(POWER_ARMOR) && !RE::PowerArmor::ActorInPowerArmor(*player) ? Find(*menu, row) : std::nullopt;
		const auto  entry = index ? menu->GetInventoryItemByListIndex(row.container, *index) : nullptr;
		const auto  item = entry && !entry->stackIndex.empty() ? RE::BGSInventoryInterface::GetSingleton()->RequestInventoryItem(entry->invHandle.id) : nullptr;
		std::string figure{ "\"models\":[]" };
		if (item && item->object == armor) {
			const RE::BSAutoReadLock lock{ player->inventoryList->rwLock };
			figure = Figure::Person(*player, { armor, item->GetInstanceData(entry->stackIndex[0]) });
		}
		panel.prisma->InteropCall(panel.view(), "showFigure", std::format("{{\"list\":{},\"row\":{},{}}}", listNumber, numbers[0], figure).c_str());
	}

	void OnTakeAll(const char* a_text, void*)
	{
		const auto menu = Menu();
		std::uint32_t list = 0;
		const std::string_view text{ a_text ? a_text : "" };
		std::from_chars(text.data(), text.data() + text.size(), list);
		if (menu && !Barter() && menu->menuMode.underlying() != kPickpocket && list == listNumber) {
			REX::INFO("transfer: take all");
			static_cast<RE::ContainerMenu*>(menu)->TakeAllItems();
			SendSoon();
		}
	}

	void OnTrade(const char* a_text, void*)
	{
		const auto             barter = Barter();
		const auto             player = RE::PlayerCharacter::GetSingleton();
		const std::string_view what{ a_text ? a_text : "" };
		if (!barter || !player) {
			return;
		}
		REX::INFO("trade: {}, {} owed, the player has {}, the vendor {}", what, Owed(*barter), player->GetGoldAmount(), VendorCaps());
		if (what.starts_with("accept ")) {
			// CompleteTrade itself doesn't look at what either side has. The page may show older numbers than these, so
			// it says how many caps short it agreed to let the vendor be.
			const auto agreed = std::strtoll(a_text + 7, nullptr, 10);
			const auto missing = -static_cast<std::int64_t>(Owed(*barter)) - VendorCaps();
			if (Owed(*barter) <= player->GetGoldAmount() && missing <= std::max<std::int64_t>(agreed, 0)) {
				barter->CompleteTrade();
			}
		} else if (what == "clear") {
			barter->ClearTradingData();
		} else if (what == "invest") {
			if (const auto caps = Investment(*barter); caps > 0 && caps <= player->GetGoldAmount()) {
				Invest(*barter, caps);
			}
		}
		SendSoon();
	}

	void OnClose(const char*, void*)
	{
		if (Menu()) {
			guardedUntil = {};
			RE::UIMessageQueue::GetSingleton()->AddMessage(shown.c_str(), RE::UI_MESSAGE_TYPE::kHide);
		}
	}

	void TakeAway()
	{
		if (const auto view = panel.view()) {
			panel.prisma->InteropCall(view, "closeTransfer", "");
			panel.prisma->Unfocus(view);
			panel.prisma->Hide(view);
		}
	}

	// Gives up, and shows the game's menu.
	void LeaveToGame()
	{
		if (!shown.empty()) {
			panel.prisma->SuppressVanillaMenu(shown.c_str(), false);
			shown.clear();
		}
	}

	void Open(void*)
	{
		const auto view = panel.view();
		if (!Menu()) {
			return;
		}
		if (!view || panel.prisma->IsUsingGamepad()) {
			REX::INFO("the game's own {} is used: page ready {}, gamepad {}", shown, view != 0, panel.prisma->IsUsingGamepad());
			LeaveToGame();
			return;
		}
		panel.close();
		guardedUntil = Clock::now() + GUARD;
		panel.prisma->SuppressVanillaMenu(shown.c_str(), true);
		panel.prisma->Show(view);
		if (!panel.prisma->Focus(view, true)) {
			REX::ERROR("PrismaUI did not give the page the keyboard and mouse, so the game's own {} is used", shown);
			panel.prisma->Hide(view);
			LeaveToGame();
			return;
		}
		covered = false;
		REX::INFO("transfer screen over {}", shown);
		Send();
	}

	// A message box from a script would stand behind the page, where nobody can answer it.
	void Cover(void*)
	{
		const auto ui = RE::UI::GetSingleton();
		if (Menu() && ui && ui->GetMenuOpen("MessageBoxMenu") && !std::exchange(covered, true)) {
			REX::INFO("a message box is open, so the page steps aside");
			TakeAway();
		}
	}
	void Uncover(void*)
	{
		const auto ui = RE::UI::GetSingleton();
		if (covered && ui && !ui->GetMenuOpen("MessageBoxMenu")) {
			covered = false;
			Open(nullptr);
		}
	}

	template <class T>
	struct Messages
	{
		static RE::UI_MESSAGE_RESULTS Hook(T* a_menu, RE::UIMessage& a_message)
		{
			const auto type = a_message.type.get();
			if (type == RE::UI_MESSAGE_TYPE::kHide && Clock::now() < guardedUntil && shown == T::MENU_NAME) {
				return RE::UI_MESSAGE_RESULTS::kIgnore;
			}
			const auto result = original(a_menu, a_message);
			if (type == RE::UI_MESSAGE_TYPE::kInventoryUpdate && shown == T::MENU_NAME) {
				SendSoon();
			}
			return result;
		}
		static void Install()
		{
			REL::Relocation<std::uintptr_t> vtable{ T::VTABLE[0] };
			original = vtable.write_vfunc(3, Hook);
		}
		static inline REL::Relocation<decltype(Hook)> original;
	};

	class MenuSink : public RE::BSTEventSink<RE::MenuOpenCloseEvent>
	{
		RE::BSEventNotifyControl ProcessEvent(const RE::MenuOpenCloseEvent& a_event, RE::BSTEventSource<RE::MenuOpenCloseEvent>*) override
		{
			const std::string_view name{ a_event.menuName.c_str() };
			const auto             later = [](PRISMA_UI_API::GameThreadTaskCallback a_task) { panel.prisma->DispatchToGameThread(a_task, nullptr); };
			if (name == "MessageBoxMenu" && !shown.empty()) {
				later(a_event.opening ? Cover : Uncover);
			} else if (name == RE::ContainerMenu::MENU_NAME ? containers : name == RE::BarterMenu::MENU_NAME && vendors) {
				if (a_event.opening) {
					shown = name;
					later(Open);
				} else if (shown == name) {
					if (!covered) {
						TakeAway();
					}
					covered = false;
					LeaveToGame();
					rows.clear();
				}
			}
			return RE::BSEventNotifyControl::kContinue;
		}
	};
}

namespace Transfer
{
	void Start(const Panel& a_panel, bool a_containers, bool a_vendors)
	{
		panel = a_panel;
		containers = a_containers;
		vendors = a_vendors;
		fireRate = ItemCardRows::RequestFireRate();
		if (!fireRate) {
			REX::WARN("ItemCardInfo.dll is missing or older than 0.12.0, so containers and vendors show no DPS");
		}
		const auto ui = RE::UI::GetSingleton();
		if (!ui) {
			return;
		}
		Messages<RE::ContainerMenu>::Install();
		Messages<RE::BarterMenu>::Install();
		static MenuSink sink;
		ui->RegisterSink(&sink);
		REX::INFO("own screens: containers {}, vendors {}", containers, vendors);
	}

	bool Showing() { return !shown.empty(); }

	void Bind(std::uint64_t a_view)
	{
		const auto prisma = panel.prisma;
		prisma->BindGameThreadUIEvent(a_view, "gameTransfer", OnMove, nullptr);
		prisma->BindGameThreadUIEvent(a_view, "gameTransferMany", OnMoveMany, nullptr);
		prisma->BindGameThreadUIEvent(a_view, "gameTransferEquip", OnEquip, nullptr);
		prisma->BindGameThreadUIEvent(a_view, "gameTransferFigure", OnFigure, nullptr);
		prisma->BindGameThreadUIEvent(a_view, "gameTakeAll", OnTakeAll, nullptr);
		prisma->BindGameThreadUIEvent(a_view, "gameTrade", OnTrade, nullptr);
		prisma->BindGameThreadUIEvent(a_view, "gameTransferClose", OnClose, nullptr);
	}
}
