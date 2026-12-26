#include "Bench.h"

#include "Attachments.h"
#include "Items.h"
#include "Json.h"
#include "Models.h"

#include <atomic>
#include <charconv>

// The PrismaUI header brings in Windows.h. Without this its ERROR macro breaks REX::ERROR.
#define NOGDI
#include "PrismaUI_F4_API.h"

namespace Bench
{
	namespace
	{
		using Value = Scaleform::GFx::Value;

		constexpr const char* INI_FILE{ ".\\Data\\F4SE\\Plugins\\FieldInventory.ini" };
		constexpr const char* PAGE{ "FieldInventory/bench.html" };
		constexpr const char* MENU{ "ExamineMenu" };
		constexpr int         MAX_TRIES{ 600 };

		PRISMA_UI_API::IVPrismaUI11* prisma{ nullptr };
		PrismaView                   view{ 0 };
		bool                         pageReady{ false };
		bool                         open{ false };
		std::atomic<int>             tries{ 0 };  // how often to look again whether the menu is ready
		bool                         described{ false };  // the menu's fields are in the log

		Scaleform::Ptr<RE::ExamineMenu> Menu()
		{
			const auto ui = RE::UI::GetSingleton();
			return ui ? ui->GetMenu<RE::ExamineMenu>() : nullptr;
		}

		bool IsWeaponBench(const RE::ExamineMenu& a_menu)
		{
			const auto base = a_menu.workbenchRef ? a_menu.workbenchRef->GetObjectReference() : nullptr;
			const auto bench = base ? base->As<RE::TESFurniture>() : nullptr;
			return bench && bench->wbData.type == RE::WorkbenchData::Type::kWeapons && !a_menu.inspectMode;
		}

		// ---- the lists of the game's menu. The names are those its own code uses.
		Value Member(const Value& a_object, const char* a_name)
		{
			Value out;
			if (a_object.IsObject()) {
				a_object.GetMember(a_name, &out);
			}
			return out;
		}

		std::string Text(const Value& a_object, const char* a_name)
		{
			const auto value = Member(a_object, a_name);
			const auto text = value.IsString() ? value.GetString() : nullptr;
			return text ? text : "";
		}

		double Number(const Value& a_object, const char* a_name)
		{
			const auto value = Member(a_object, a_name);
			return value.IsInt()     ? value.GetInt() :
			       value.IsUInt()    ? value.GetUInt() :
			       value.IsNumber()  ? value.GetNumber() :
			       value.IsBoolean() ? (value.GetBoolean() ? 1.0 : 0.0) :
			                           0.0;
		}

		bool Flag(const Value& a_object, const char* a_name) { return Number(a_object, a_name) != 0.0; }

		int Selected(const Value& a_list) { return static_cast<int>(Number(a_list, "selectedIndex")); }

		template <class F>
		std::string Each(const Value& a_array, F a_describe)
		{
			std::string out;
			for (std::uint32_t i = 0; a_array.IsArray() && i < a_array.GetArraySize(); ++i) {
				Value entry;
				a_array.GetElement(i, &entry);
				out += (out.empty() ? "{" : ",{") + a_describe(entry, i) + "}";
			}
			return out;
		}

		// What the menu's own page calls when the player does something.
		Value Call(RE::ExamineMenu& a_menu, const char* a_function, std::span<const Value> a_arguments = {})
		{
			Value result;
			auto  game = Member(a_menu.menuObj, "BGSCodeObj");
			if (!game.IsObject() || !game.Invoke(a_function, &result, a_arguments.data(), a_arguments.size())) {
				REX::WARN("bench: the game's menu has no {}", a_function);
			}
			return result;
		}

		bool Select(RE::ExamineMenu& a_menu, const char* a_list, int a_index)
		{
			auto       list = Member(a_menu.menuObj, a_list);
			const auto entries = Member(list, "entryList");
			if (!entries.IsArray() || a_index < 0 || a_index >= static_cast<int>(entries.GetArraySize())) {
				return false;
			}
			return list.SetMember("selectedIndex", Value{ a_index });
		}

		// The list holds the whole inventory. The menu's own page shows the entries whose flags match its filter.
		std::vector<int> Guns(const RE::ExamineMenu& a_menu)
		{
			const auto       list = Member(a_menu.menuObj, "InventoryListObject");
			const auto       entries = Member(list, "entryList");
			const auto       filter = static_cast<std::int64_t>(Number(Member(list, "filterer"), "itemFilter"));
			std::vector<int> out;
			for (std::uint32_t i = 0; entries.IsArray() && i < entries.GetArraySize(); ++i) {
				Value entry;
				entries.GetElement(i, &entry);
				if (!entry.HasMember("filterFlag") || (static_cast<std::int64_t>(Number(entry, "filterFlag")) & filter)) {
					out.push_back(static_cast<int>(i));
				}
			}
			return out;
		}

		// ---- what the page gets
		struct Gun
		{
			RE::BGSInventoryItem*              item{ nullptr };
			const RE::BGSInventoryItem::Stack* stack{ nullptr };
			std::uint32_t                      stackID{ 0 };
		};

		Gun CurrentGun(RE::ExamineMenu& a_menu)
		{
			const auto  index = a_menu.GetSelectedIndex();
			const auto  inventory = RE::BGSInventoryInterface::GetSingleton();
			const auto& entries = a_menu.invInterface.stackedEntries;
			if (!inventory || a_menu.invInterface.entriesInvalid || index >= entries.size()) {
				return {};
			}
			const auto& entry = entries[index];
			Gun         out;
			out.item = const_cast<RE::BGSInventoryItem*>(inventory->RequestInventoryItem(entry.invHandle.id));
			out.stackID = entry.stackIndex.empty() ? 0 : entry.stackIndex[0];
			auto stack = out.item ? out.item->stackData.get() : nullptr;
			for (std::uint32_t i = 0; stack && i < out.stackID; ++i) {
				stack = stack->nextStack.get();
			}
			out.stack = stack;
			return stack ? out : Gun{};
		}

		// Once a session, for the log: every field of the first entry of each list.
		void LogFields(const RE::ExamineMenu& a_menu)
		{
			if (std::exchange(described, true)) {
				return;
			}
			for (const auto name : { "InventoryListObject", "ModSlotListObject", "ModListObject", "RequirementsListObject" }) {
				const auto  entries = Member(Member(a_menu.menuObj, name), "entryList");
				Value       first;
				std::string fields;
				if (entries.IsArray() && entries.GetArraySize() > 0 && entries.GetElement(0, &first) && first.IsObject()) {
					first.VisitMembers([&](const char* a_name, const Value& a_value) {
						fields += std::format(" {}={}", a_name, a_value.IsString() ? a_value.GetString() : std::format("{:g}", Number(first, a_name)));
					});
				}
				REX::INFO("bench: {} has {} entries;{}", name, entries.IsArray() ? entries.GetArraySize() : 0, fields);
			}
		}

		void Send()
		{
			const auto menu = Menu();
			const auto player = RE::PlayerCharacter::GetSingleton();
			if (!open || !menu || !player || !player->inventoryList) {
				return;
			}
			const auto& root = menu->menuObj;
			const auto  guns = Member(root, "InventoryListObject");
			const auto  slots = Member(root, "ModSlotListObject");
			const auto  mods = Member(root, "ModListObject");

			std::string gun, changed, modList;
			{
				const Items::Writer      writer{ *player };
				const RE::BSAutoReadLock lock{ player->inventoryList->rwLock };
				const auto               current = CurrentGun(*menu);
				if (current.item) {
					gun = writer.Describe(*current.item, current.stackID, *current.stack);
					// The copy the game puts the chosen part on, to show what it would do.
					if (auto& copy = menu->moddedInventoryItem; copy.object == current.item->object && copy.stackData) {
						changed = writer.Describe(copy, 0, *copy.stackData);
					}
				}
				const auto weapon = current.item ? current.item->object->As<RE::TESObjectWEAP>() : nullptr;
				modList = Each(Member(mods, "entryList"), [&](const Value& a_mod, std::uint32_t a_index) {
					const auto mod = a_index < menu->modChoiceArray.size() ? menu->modChoiceArray[a_index].mod : nullptr;
					return std::format("\"id\":{},\"name\":{},\"about\":{},\"fitted\":{},\"loose\":{},\"can\":{},\"tagged\":{},\"changes\":[{}],\"perks\":[{}]",
						mod ? mod->GetFormID() : 0, JsonText(Text(a_mod, "text")), JsonText(Text(a_mod, "description")), Flag(a_mod, "equipState"), Flag(a_mod, "hasLooseMod"),
						Flag(a_mod, "hasRequired"), Flag(a_mod, "modTaggedForSearch"),
						weapon && mod ? Attachments::Changes(*weapon, *current.item, current.stackID, *mod) : "",
						Each(Member(a_mod, "perkData"), [](const Value& a_perk, std::uint32_t) {
							return std::format("\"name\":{},\"rank\":{:g},\"locked\":{}", JsonText(Text(a_perk, "perkName")), Number(a_perk, "perkRank"), Flag(a_perk, "perkLocked"));
						}));
				});
			}
			std::string gunList;
			for (const auto index : Guns(*menu)) {
				Value entry;
				Member(guns, "entryList").GetElement(static_cast<std::uint32_t>(index), &entry);
				gunList += std::format("{}{{\"index\":{},\"name\":{}}}", gunList.empty() ? "" : ",", index, JsonText(Text(entry, "text")));
			}
			const auto slotList = Each(Member(slots, "entryList"), [](const Value& a_slot, std::uint32_t) {
				return std::format("\"name\":{},\"now\":{}", JsonText(Text(a_slot, "slotName")), JsonText(Text(a_slot, "text")));
			});
			const auto needs = Each(Member(Member(root, "RequirementsListObject"), "entryList"), [](const Value& a_need, std::uint32_t) {
				const auto name = Text(a_need, "name");
				return std::format("\"name\":{},\"have\":{:g},\"need\":{:g}", JsonText(name.empty() ? Text(a_need, "text") : name), Number(a_need, "accountedFor"), Number(a_need, "requiredCount"));
			});
			LogFields(*menu);

			const auto color = [](const char* a_name, std::int32_t a_default) {
				const auto setting = RE::GetINISetting(a_name);
				return std::clamp(setting ? setting->GetInt() : a_default, 0, 255);
			};
			const auto json = std::format(
				"{{\"color\":[{},{},{}],\"guns\":[{}],\"gun\":{},\"now\":{},\"then\":{},\"slots\":[{}],\"slot\":{},\"mods\":[{}],\"mod\":{},\"needs\":[{}]}}",
				color("iHUDColorR:Interface", 18), color("iHUDColorG:Interface", 255), color("iHUDColorB:Interface", 21), gunList, Selected(guns),
				gun.empty() ? "null" : "{" + gun + "}", changed.empty() ? "null" : "{" + changed + "}", slotList, Selected(slots), modList, Selected(mods), needs);
			if (static std::string last; last != json) {
				REX::INFO("bench: sent {}", json);
				last = json;
			}
			prisma->InteropCall(view, "showBench", json.c_str());
		}

		void Hide()
		{
			if (!std::exchange(open, false)) {
				return;
			}
			prisma->SuppressVanillaMenu(MENU, false);
			if (prisma->IsValid(view)) {
				prisma->InteropCall(view, "onClose", "");
				prisma->Unfocus(view);
				prisma->Hide(view);
			}
			REX::INFO("bench: closed");
		}

		void Build(RE::ExamineMenu& a_menu)
		{
			const auto mods = Member(a_menu.menuObj, "ModListObject");
			Value      mod;
			const auto entries = Member(mods, "entryList");
			const auto index = Selected(mods);
			if (!entries.IsArray() || index < 0 || !entries.GetElement(static_cast<std::uint32_t>(index), &mod) || Flag(mod, "equipState")) {
				return;
			}
			if (!Flag(mod, "hasLooseMod")) {
				const std::array automatic{ Value{ true } };
				const auto       enough = Call(a_menu, "CheckRequirements", automatic);
				if (!enough.IsBoolean() || !enough.GetBoolean()) {
					prisma->InteropCall(view, "showRefusal", "You don't have what this needs");
					return;
				}
			}
			REX::INFO("bench: build {}", Text(mod, "text"));
			Call(a_menu, "ConfirmBuild");
		}

		// Lists the parts for the chosen slot.
		void FillMods(RE::ExamineMenu& a_menu)
		{
			const auto       mods = Member(a_menu.menuObj, "ModListObject");
			const std::array arguments{ Member(mods, "entryList"), mods };
			Call(a_menu, "FillModPartArray", arguments);
		}

		void ToGun(RE::ExamineMenu& a_menu, int a_index)
		{
			if (Select(a_menu, "InventoryListObject", a_index)) {
				Call(a_menu, "SwitchBaseItem");
				Select(a_menu, "ModSlotListObject", 0);
				FillMods(a_menu);
			}
		}

		// The gun in hand, else the first one.
		void ToFirstGun(RE::ExamineMenu& a_menu)
		{
			const auto guns = Guns(a_menu);
			const auto entries = Member(Member(a_menu.menuObj, "InventoryListObject"), "entryList");
			const auto held = std::ranges::find_if(guns, [&](int a_index) {
				Value entry;
				return entries.GetElement(static_cast<std::uint32_t>(a_index), &entry) && Flag(entry, "equipState");
			});
			if (!guns.empty()) {
				ToGun(a_menu, held != guns.end() ? *held : guns.front());
			}
		}

		// "gun 3", "slot 2", "mod 4", "revert", "tag", "build", "state", "own" or "close"
		void OnBench(const char* a_text, void*)
		{
			const auto menu = Menu();
			if (!open || !menu || !a_text) {
				return;
			}
			const std::string_view text{ a_text };
			const auto             split = text.find(' ');
			const auto             what = text.substr(0, split);
			int                    index = -1;
			if (split != text.npos) {
				std::from_chars(text.data() + split + 1, text.data() + text.size(), index);
			}
			if (what == "close") {
				Hide();
				menu->queueHide = true;  // as the game does once the player has said yes to leaving
				return;
			}
			if (what == "own") {
				Hide();
				return;
			}
			if (what == "gun") {
				ToGun(*menu, index);
			} else if (what == "slot" && Select(*menu, "ModSlotListObject", index)) {
				FillMods(*menu);
			} else if (what == "mod" && Select(*menu, "ModListObject", index)) {
				Value list;
				menu->uiMovie->CreateArray(&list);
				const std::array arguments{ Value{ index }, list };
				Call(*menu, "SwitchMod", arguments);
				Call(*menu, "UpdateRequirements");
			} else if (what == "revert") {
				Call(*menu, "RevertChanges");
			} else if (what == "tag") {
				Call(*menu, "ToggleFavoriteMod");
			} else if (what == "build") {
				Build(*menu);
			}
			Send();
		}

		void OnModels(const char* a_text, void*)
		{
			if (open && a_text) {
				prisma->InteropCall(view, "showModels", Models::Prepare(a_text).c_str());
			}
		}

		void OnPageReady(PrismaView a_view)
		{
			prisma->RegisterConsoleCallback(a_view, [](PrismaView, PRISMA_UI_API::ConsoleMessageLevel, const char* a_message) {
				REX::INFO("bench page: {}", a_message ? a_message : "");
			});
			prisma->BindGameThreadUIEvent(a_view, "gameBench", OnBench, nullptr);
			prisma->BindGameThreadUIEvent(a_view, "gameModels", OnModels, nullptr);
			pageReady = true;
			REX::INFO("bench: page ready");
		}

		// The menu fills its lists a little after it opens, so this runs every frame until it has.
		void Open()
		{
			const auto menu = Menu();
			if (open || !menu || tries <= 0) {
				return;
			}
			if (!menu->initialized || !Member(Member(menu->menuObj, "InventoryListObject"), "entryList").IsArray()) {
				if (--tries == 0) {
					REX::WARN("bench: the game's menu didn't get ready, so it stays");
				}
				return;
			}
			const auto waited = MAX_TRIES - tries.exchange(0);
			if (!IsWeaponBench(*menu) || !pageReady || !prisma->IsValid(view) || prisma->IsAnyPanelVisible(view)) {
				REX::INFO("bench: the game's own menu stays");
				return;
			}
			prisma->Show(view);
			if (!prisma->Focus(view, false)) {
				REX::ERROR("bench: PrismaUI did not give the page the keyboard and mouse");
				prisma->Hide(view);
				return;
			}
			prisma->SuppressVanillaMenu(MENU, true);
			open = true;
			REX::INFO("bench: opened after {} frames", waited);
			ToFirstGun(*menu);
			Send();
		}
	}

	void Start(PRISMA_UI_API::IVPrismaUI11& a_prisma)
	{
		if (REX::W32::GetPrivateProfileIntA("Workbench", "bWeapons", 0, INI_FILE) != 0) {
			prisma = &a_prisma;
		}
		REX::INFO("bench: our own weapon workbench is {}", prisma ? "on" : "off");
	}

	void Load()
	{
		if (!prisma || (view && prisma->IsValid(view))) {
			return;
		}
		open = false;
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

	void Update()
	{
		if (tries > 0) {
			F4SE::GetTaskInterface()->AddTask(Open);
		}
	}

	void MenuOpened()
	{
		if (prisma) {
			tries = MAX_TRIES;
		}
	}

	void MenuClosed()
	{
		if (prisma) {
			tries = 0;
			F4SE::GetTaskInterface()->AddTask(Hide);
		}
	}
}
