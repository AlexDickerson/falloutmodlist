#include "Bench.h"

#include "Attachments.h"
#include "Figure.h"
#include "Fit.h"
#include "GameGun.h"
#include "Items.h"
#include "Json.h"
#include "Models.h"

#include <atomic>
#include <charconv>
#include <filesystem>
#include <fstream>
#include <map>
#include <optional>
#include <set>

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
		constexpr int         MAX_TRIES{ 600 };
		constexpr int GUN_TRIES{ 5 };  // for each choice of a gun
		constexpr int         CLOSE_WAIT{ 600 };  // frames to wait at the most before leaving
		constexpr int         CLOSE_QUIET{ 10 };  // frames it has to have been loaded
		constexpr int         REPORT_AFTER{ 180 };
		constexpr const char* LENGTHS_FILE{ "Data\\F4SE\\Plugins\\FieldInventory\\lengths.json" };
		constexpr const char* FIT_FOLDER{ "Data\\F4SE\\Plugins\\FieldInventory\\fit" };

		enum class Station
		{
			kWeapon,
			kArmor,
			kPower,
			kRobot,
			kRecipes,  // chemistry, cooking and whatever else lists things to make
			kNone
		};

		struct About
		{
			const char* name;     // for the page
			const char* setting;  // in the ini
			const char* title;
		};
		constexpr std::array ABOUT{
			About{ "weapon", "bWeapons", "Weapon workbench" },
			About{ "armor", "bArmor", "Armor workbench" },
			About{ "power", "bPowerArmor", "Power armor station" },
			About{ "robot", "bRobots", "Robot workbench" },
			About{ "recipes", "bRecipes", "" },  // goes by its name in the game
		};

		// All of these are ExamineMenu or derive from it, with the same lists and functions.
		constexpr std::array MENUS{ "ExamineMenu", "PowerArmorModMenu", "RobotModMenu", "CookingMenu" };

		bool              openStanding{ false };  // bOpenStanding: a bench opens without the player sitting down to it
		std::atomic<bool> standing{ false };      // the menu that is open was opened that way

		PRISMA_UI_API::IVPrismaUI11* prisma{ nullptr };
		PrismaView                   view{ 0 };
		bool                         pageReady{ false };
		bool                         open{ false };
		std::atomic<int>             tries{ 0 };          // how often to look again whether the menu is ready
		std::atomic<const char*>     current{ MENUS[0] };  // the menu that opened last, one of MENUS
		Station                      station{ Station::kNone };
		std::set<Station>            enabled;
		std::set<Station>            described;  // the menu's fields are in the log
		std::vector<std::uint32_t>   counts;     // how many recipes each kind has
		std::atomic<bool>            listing{ false };  // waiting for the slots of a newly chosen piece
		bool                         sent = false;      // the page has had the state since the bench opened
		// A part is shown on the gun and not built. Some parts change which slots the gun has, and going through the
		// slots or choosing one again then would list the parts anew, so that building found the fitted one chosen.
		bool                         previewing = false;
		std::atomic<int>             closing{ 0 };      // frames left to wait before leaving, 0 if not leaving
		int                          quiet{ 0 };
		// To find out why the menu sometimes isn't destroyed after leaving, which leaves the player stuck.
		std::atomic<const RE::ExamineMenu*> watched{ nullptr };  // the menu that was asked to close, until it is destroyed
		std::atomic<int>                    report{ 0 };         // frames until saying how leaving went
		void* (*destroy)(RE::ExamineMenu*, std::uint32_t){ nullptr };

		void* Destroy(RE::ExamineMenu* a_menu, std::uint32_t a_flags)
		{
			REX::INFO("bench: the menu {:X} is destroyed on thread {}", reinterpret_cast<std::uintptr_t>(a_menu), REX::W32::GetCurrentThreadId());
			const RE::ExamineMenu* expected = a_menu;
			watched.compare_exchange_strong(expected, nullptr);
			return destroy(a_menu, a_flags);
		}

		// The cooking menu has a destructor of its own.
		decltype(destroy) destroyCooking{ nullptr };

		void* DestroyCooking(RE::ExamineMenu* a_menu, std::uint32_t a_flags)
		{
			REX::INFO("bench: the cooking menu {:X} is destroyed", reinterpret_cast<std::uintptr_t>(a_menu));
			const RE::ExamineMenu* expected = a_menu;
			watched.compare_exchange_strong(expected, nullptr);
			return destroyCooking(a_menu, a_flags);
		}

		int SitState()
		{
			const auto player = RE::PlayerCharacter::GetSingleton();
			return player ? static_cast<int>(player->DoGetSitSleepState()) : -1;
		}

		// The attach point of each slot of the chosen gun, and the model of a part that goes there.
		struct Slot
		{
			std::uint16_t point{ 0xFFFF };
			std::string   spare;
			bool          hidden{ false };  // a receiver or fire mode with nothing to choose
		};
		std::map<std::string, Slot> gunSlots;  // by the slot's name
		std::string                 surveyed;  // the gun and slot names that they belong to
		// The weapon menu moves a slot elsewhere in its list when it is chosen. The page keeps this order.
		std::vector<std::string> slotOrder;
		std::string              wantedSlot;  // the one the page shows the parts of
		int                      wantedGun{ -1 };  // the one the page shows, by its number in the menu's list
		std::uint32_t            gunsThen{ 0 };    // how long that list was

		// What was just built on. Building sorts the game's list again, and its menu can stay at the number it had, which
		// is then another item (seen in play). The numbers change, so this is found again by what it is.
		struct Built
		{
			const RE::TESBoundObject*  object{ nullptr };
			std::vector<std::uint32_t> parts;  // as they are once built
			int                        frames{ 0 };
		};
		std::optional<Built> built;
		constexpr int        BUILT_FRAMES{ 60 };
		int                      gunTries{ 0 };    // how often it may still be chosen again
		std::set<std::pair<RE::TESFormID, RE::TESFormID>> misfits;  // weapon mods that don't go together, the lower ID first

		Scaleform::Ptr<RE::ExamineMenu> Menu()
		{
			const auto ui = RE::UI::GetSingleton();
			const auto menu = ui ? ui->GetMenu(current.load()) : nullptr;
			return Scaleform::Ptr{ static_cast<RE::ExamineMenu*>(menu.get()) };
		}

		Station StationOf(const RE::ExamineMenu& a_menu)
		{
			const std::string_view name{ current.load() };
			if (a_menu.inspectMode) {
				return Station::kNone;
			}
			if (name != MENUS[0]) {
				return name == MENUS[1] ? Station::kPower : name == MENUS[2] ? Station::kRobot : Station::kRecipes;
			}
			const auto base = a_menu.workbenchRef ? a_menu.workbenchRef->GetObjectReference() : nullptr;
			const auto bench = base ? base->As<RE::TESFurniture>() : nullptr;
			using Type = RE::WorkbenchData::Type;
			return !bench                               ? Station::kNone :
			       bench->wbData.type == Type::kWeapons ? Station::kWeapon :
			       bench->wbData.type == Type::kArmor   ? Station::kArmor :
			                                              Station::kNone;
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
		std::vector<int> Shown(const RE::ExamineMenu& a_menu)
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
		struct Entry
		{
			RE::BGSInventoryItem*              item{ nullptr };
			const RE::BGSInventoryItem::Stack* stack{ nullptr };
			std::uint32_t                      stackID{ 0 };
		};

		Entry EntryAt(RE::ExamineMenu& a_menu, std::uint32_t a_index)
		{
			const auto  inventory = RE::BGSInventoryInterface::GetSingleton();
			const auto& entries = a_menu.invInterface.stackedEntries;
			if (!inventory || a_menu.invInterface.entriesInvalid || a_index >= entries.size()) {
				return {};
			}
			const auto& entry = entries[a_index];
			Entry       out;
			out.item = const_cast<RE::BGSInventoryItem*>(inventory->RequestInventoryItem(entry.invHandle.id));
			out.stackID = entry.stackIndex.empty() ? 0 : entry.stackIndex[0];
			auto stack = out.item ? out.item->stackData.get() : nullptr;
			for (std::uint32_t i = 0; stack && i < out.stackID; ++i) {
				stack = stack->nextStack.get();
			}
			out.stack = stack;
			return stack ? out : Entry{};
		}

		// The attachments on something, in an order that doesn't depend on how they were put on.
		std::vector<std::uint32_t> PartsOf(const RE::ExtraDataList* a_extra)
		{
			std::vector<std::uint32_t> out;
			const auto*                extra = a_extra ? a_extra->GetByType<RE::BGSObjectInstanceExtra>() : nullptr;
			for (const auto& data : extra ? extra->GetIndexData() : std::span<RE::BGSMod::ObjectIndexData>{}) {
				if (!data.disabled) {
					out.push_back(data.objectID);
				}
			}
			std::ranges::sort(out);
			return out;
		}

		// How much of its health something has left, from 0 to 1. Without a record of it, it is whole.
		float Health(const RE::BGSInventoryItem::Stack& a_stack)
		{
			const auto extra = a_stack.extra.get();
			const auto health = extra && extra->HasType(RE::EXTRA_DATA_TYPE::kHealth) ? extra->GetHealthPerc() : 1.0f;
			return std::clamp(health, 0.0f, 1.0f);
		}

		// What there is to build with, by material: the player's things and what the station shares, as the game counts them.
		using Stock = std::map<const RE::TESForm*, std::uint32_t>;

		Stock Materials(RE::ExamineMenu& a_menu)
		{
			Stock                    out;
			auto&                    all = a_menu.optimizedAutoBuildInv;
			const RE::BSAutoReadLock lock{ all.rwLock };
			for (const auto& item : all.data) {
				std::uint32_t count = 0;
				for (auto stack = item.stackData.get(); stack; stack = stack->nextStack.get()) {
					count += stack->GetCount();
				}
				if (!item.object) {
					continue;
				}
				out[item.object] += count;
				const auto junk = item.object->As<RE::TESObjectMISC>();
				if (junk && junk->componentData) {
					for (const auto& [component, amount] : *junk->componentData) {
						out[component] += count * amount.i;
					}
				}
			}
			return out;
		}

		// How many of its product a recipe can make from that.
		std::uint32_t CanMake(const RE::BGSConstructibleObject& a_recipe, const Stock& a_stock)
		{
			std::uint32_t times = 999;
			if (!a_recipe.requiredItems || a_recipe.requiredItems->empty()) {
				return 0;
			}
			for (const auto& [form, amount] : *a_recipe.requiredItems) {
				const auto have = a_stock.find(form);
				times = amount.i == 0 ? times : std::min(times, have == a_stock.end() ? 0 : have->second / amount.i);
			}
			return times * std::max<std::uint32_t>(a_recipe.data.numConstructed, 1);
		}

		// The game's own card of what is chosen, for things that aren't in an inventory.
		std::string GameCard(const RE::ExamineMenu& a_menu)
		{
			std::string out;
			const auto  rows = Member(Member(a_menu.menuObj, "ItemCardList_mc"), "InfoObj");
			for (std::uint32_t i = 0; rows.IsArray() && i < rows.GetArraySize(); ++i) {
				Value row;
				rows.GetElement(i, &row);
				auto       label = Text(row, "text");
				const auto value = Member(row, "value");
				if (label.empty() || Flag(row, "showAsDescription")) {
					continue;
				}
				// The installed menu's rows are named by keys, with the kind of damage as a number (seen in the game).
				if (label == "$dmg" || label == "$dr") {
					if (Number(row, "value") == 0.0 && Number(row, "difference") == 0.0) {
						continue;  // the game's menu leaves these out too
					}
					static constexpr std::array KINDS{ "Ballistic", "Poison", "Fire", "Energy", "Cryo", "Radiation" };
					const auto                  kind = static_cast<std::size_t>(Number(row, "damageType"));
					const std::string           name = kind >= 1 && kind <= KINDS.size() ? KINDS[kind - 1] : "Other";
					label = label == "$dmg" ? name + " damage" : name + " threshold";
				} else if (label == "$health") {
					label = "Health";
				}
				const auto shown = value.IsString() ? std::string{ value.GetString() } : std::format("{:g}", std::round(Number(row, "value") * 10.0) / 10.0);
				out += std::format("{}[{},{},{:g}]", out.empty() ? "" : ",", JsonText(label), JsonText(shown), Number(row, "difference"));
			}
			return out;
		}

		// Once a session, for the log: every field of the first entry of each list.
		void LogFields(const RE::ExamineMenu& a_menu)
		{
			if (!described.insert(station).second) {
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

		std::uint32_t Carried(const RE::PlayerCharacter& a_player, const RE::TESBoundObject& a_object)
		{
			std::uint32_t count = 0;
			for (const auto& item : a_player.inventoryList->data) {
				for (auto stack = item.object == &a_object ? item.stackData.get() : nullptr; stack; stack = stack->nextStack.get()) {
					count += stack->GetCount();
				}
			}
			return count;
		}

		// What it takes to repair the chosen piece of a power armor.
		std::string RepairNeeds(const RE::PowerArmorModMenu& a_menu, const Stock& a_stock)
		{
			std::string out;
			const auto  recipe = a_menu.repairData.recipe;
			if (recipe && recipe->requiredItems) {
				for (const auto& [form, amount] : *recipe->requiredItems) {
					const auto have = a_stock.find(form);
					out += std::format("{}{{\"name\":{},\"have\":{},\"need\":{}}}", out.empty() ? "" : ",", JsonText(form ? RE::TESFullName::GetFullName(*form) : std::string_view{}), have == a_stock.end() ? 0 : have->second, amount.i);
				}
			}
			return out;
		}

		// The charge of the fusion core in the frame, in percent, or -1 without one.
		int Core(const RE::ExamineMenu& a_menu)
		{
			const auto list = a_menu.workbenchRef ? a_menu.workbenchRef->inventoryList : nullptr;
			if (!list) {
				return -1;
			}
			const RE::BSAutoReadLock lock{ list->rwLock };
			for (const auto& item : list->data) {
				if (item.object && item.object->Is(RE::ENUM_FORM_ID::kAMMO) && item.stackData) {
					return static_cast<int>(std::round(Health(*item.stackData) * 100.0f));
				}
			}
			return -1;
		}

		// The game's name for the station, without the tag that sorting mods put in front.
		std::string Title(const RE::ExamineMenu& a_menu)
		{
			const auto fixed = ABOUT[static_cast<std::size_t>(station)].title;
			if (*fixed || !a_menu.workbenchRef) {
				return fixed;
			}
			const auto  name = a_menu.workbenchRef->GetDisplayFullName();
			std::string out{ name ? name : "" };
			if (const auto end = out.find("] "); out.starts_with('[') && end != out.npos) {
				out.erase(0, end + 2);
			}
			return out;
		}

		// ---- opening without sitting down
		// The game's furniture step opens the menu as the player starts to sit down, and leaving then takes as long as
		// getting up. The menu itself asks nothing about that, so this opens it at once. A menu opened like this has to
		// be closed by message: the game only acts on queueHide while the player sits.
		void CloseMenu(RE::ExamineMenu& a_menu)
		{
			if (standing) {
				RE::UIMessageQueue::GetSingleton()->AddMessage(current.load(), RE::UI_MESSAGE_TYPE::kHide);
			} else {
				a_menu.queueHide = true;
			}
		}

		// Stations whose page was tried standing. Power armor and robot stations hold what they work on, so they stay.
		bool Stands(const RE::TESFurniture& a_bench)
		{
			using Type = RE::WorkbenchData::Type;
			const auto type = a_bench.wbData.type;
			return type == Type::kWeapons   ? enabled.contains(Station::kWeapon) :
			       type == Type::kArmor     ? enabled.contains(Station::kArmor) :
			       type == Type::kCreateObject || type == Type::kAlchemy ? enabled.contains(Station::kRecipes) :
			                                                             false;
		}

		bool (*activate)(RE::TESFurniture*, RE::TESObjectREFR*, RE::TESObjectREFR*, RE::TESBoundObject*, std::int32_t){ nullptr };
		bool Activate(RE::TESFurniture* a_this, RE::TESObjectREFR* a_bench, RE::TESObjectREFR* a_actor, RE::TESBoundObject* a_object, std::int32_t a_count)
		{
			const auto player = RE::PlayerCharacter::GetSingleton();
			// Only when our page will be there: the game's own menu could not be left standing.
			if (player && a_actor == player && a_bench && !open && Stands(*a_this) && !player->IsInCombat() && SitState() == 0 &&
				pageReady && prisma->IsValid(view) && !prisma->IsAnyPanelVisible(view)) {
				REX::INFO("bench: opening {:08X} standing", a_bench->GetFormID());
				standing = true;
				RE::UIUtils::ShowCraftingMenu(a_bench);
				return true;
			}
			return activate(a_this, a_bench, a_actor, a_object, a_count);
		}

		void FillMods(RE::ExamineMenu& a_menu);

		std::vector<std::string> SlotNames(const RE::ExamineMenu& a_menu)
		{
			const auto               entries = Member(Member(a_menu.menuObj, "ModSlotListObject"), "entryList");
			std::vector<std::string> out;
			for (std::uint32_t i = 0; entries.IsArray() && i < entries.GetArraySize(); ++i) {
				Value entry;
				entries.GetElement(i, &entry);
				out.emplace_back(Text(entry, "slotName"));
			}
			return out;
		}

		std::string ChosenSlot(const RE::ExamineMenu& a_menu)
		{
			const auto names = SlotNames(a_menu);
			const auto index = Selected(Member(a_menu.menuObj, "ModSlotListObject"));
			return index >= 0 && index < static_cast<int>(names.size()) ? names[index] : std::string{};
		}

		// Chooses a slot by name and lists its parts, again if that moved it.
		bool ToSlot(RE::ExamineMenu& a_menu, const std::string& a_name)
		{
			for (int tries = 0; tries < 3; ++tries) {
				const auto names = SlotNames(a_menu);
				const auto found = std::ranges::find(names, a_name);
				if (found == names.end() || !Select(a_menu, "ModSlotListObject", static_cast<int>(found - names.begin()))) {
					return false;
				}
				FillMods(a_menu);
				if (ChosenSlot(a_menu) == a_name) {
					return true;
				}
			}
			REX::WARN("bench: the slot {} doesn't stay chosen", a_name);
			return false;
		}

		// The list is sorted again a little after its parts are listed, and the menu's choice stays at the old
		// number, which then is another slot. This puts it back. True if it had moved.
		bool KeepSlot(RE::ExamineMenu& a_menu)
		{
			if (station != Station::kWeapon || previewing || wantedSlot.empty() || a_menu.queueItemHighlight || ChosenSlot(a_menu) == wantedSlot) {
				return false;
			}
			const auto names = SlotNames(a_menu);
			const auto found = std::ranges::find(names, wantedSlot);
			return found != names.end() && Select(a_menu, "ModSlotListObject", static_cast<int>(found - names.begin()));
		}

		// Every gun has one receiver with all its fire modes, so a row for it offers nothing.
		bool IsReceiver(std::uint16_t a_point)
		{
			const auto keyword = RE::BGSKeyword::GetTypedKeywordByIndex(RE::KeywordType::kAttachPoint, a_point);
			const auto text = keyword ? keyword->formEditorID.c_str() : nullptr;
			std::string id{ text ? text : "" };
			std::ranges::transform(id, id.begin(), [](unsigned char a_char) { return static_cast<char>(std::tolower(a_char)); });
			for (const auto word : { "receiver", "firemode", "selector", "fireselect", "firingmode", "firerate" }) {
				if (id.contains(word)) {
					return true;
				}
			}
			return false;
		}

		bool HiddenSlot(const std::string& a_name)
		{
			const auto slot = station == Station::kWeapon ? gunSlots.find(a_name) : gunSlots.end();
			return slot != gunSlots.end() && slot->second.hidden;
		}

		// Keeps the page's order: slots that stay keep their place, new ones go to the end.
		void OrderSlots(const RE::ExamineMenu& a_menu)
		{
			const auto names = SlotNames(a_menu);
			std::erase_if(slotOrder, [&](const std::string& a_name) { return !std::ranges::contains(names, a_name) || HiddenSlot(a_name); });
			for (const auto& name : names) {
				if (!std::ranges::contains(slotOrder, name) && !HiddenSlot(name)) {
					slotOrder.push_back(name);
				}
			}
		}

		// The game says which parts fit only for the chosen slot, so the page's picture of the gun needs one look at
		// each slot. Only when the gun or its slots change.
		void Survey(RE::ExamineMenu& a_menu)
		{
			auto names = SlotNames(a_menu);
			std::ranges::sort(names);
			auto now = std::format("{}", Selected(Member(a_menu.menuObj, "InventoryListObject")));
			for (const auto& name : names) {
				now += "|" + name;
			}
			if (now == surveyed || previewing) {
				return;
			}
			if (a_menu.queueItemHighlight) {
				listing = true;  // too early: ListSlots looks again once the model has loaded, and sends the page the result
				return;
			}
			surveyed = std::move(now);
			gunSlots.clear();
			const auto chosen = ChosenSlot(a_menu);
			for (const auto& name : names) {
				if (!ToSlot(a_menu, name)) {
					continue;
				}
				Slot        slot;
				std::size_t choices = 0;
				for (std::uint32_t j = 0; j < a_menu.modChoiceArray.size(); ++j) {
					if (const auto mod = a_menu.modChoiceArray[j].mod) {
						++choices;
						if (slot.spare.empty()) {
							slot.point = mod->attachPoint.keywordIndex;
							const auto file = static_cast<RE::TESModel*>(mod)->GetModel();
							slot.spare = file ? file : "";
						}
					}
				}
				slot.hidden = choices == 1 && IsReceiver(slot.point);
				gunSlots.emplace(name, std::move(slot));
			}
			ToSlot(a_menu, chosen);
		}

		// The model of the part that is in each slot, by attach point.
		std::map<std::uint16_t, std::string> Fitted(const RE::ExtraDataList* a_extra)
		{
			std::map<std::uint16_t, std::string> out;
			if (const auto parts = a_extra ? a_extra->GetByType<RE::BGSObjectInstanceExtra>() : nullptr) {
				for (const auto& part : parts->GetIndexData()) {
					const auto form = part.disabled ? nullptr : RE::TESForm::GetFormByID(part.objectID);
					if (form && form->Is(RE::ENUM_FORM_ID::kOMOD)) {
						const auto mod = static_cast<RE::BGSMod::Attachment::Mod*>(form);
						const auto file = static_cast<RE::TESModel*>(mod)->GetModel();
						if (file && *file) {
							out.try_emplace(mod->attachPoint.keywordIndex, file);
						}
					}
				}
			}
			return out;
		}

		// Parts that don't go together, from every file in FIT_FOLDER. The page leaves out what doesn't fit the gun.
		// Which weapon mods are one stock at different lengths, for the page to read.
		std::string lengths;
		void        LoadLengths()
		{
			std::ifstream file{ LENGTHS_FILE, std::ios::binary };
			lengths.assign(std::istreambuf_iterator<char>{ file }, {});
			if (lengths.starts_with("\xEF\xBB\xBF")) {
				lengths.erase(0, 3);
			}
		}

		// "file.esp|00ABCD", as lengths.json names a part.
		std::string KeyOf(RE::TESForm& a_form)
		{
			const auto file = a_form.GetFile(0);
			return file ? std::format("{}|{:06X}", file->GetFilename(), a_form.GetLocalFormID()) : std::string{};
		}

		void LoadMisfits()
		{
			const auto data = RE::TESDataHandler::GetSingleton();
			std::error_code error;
			std::size_t     missing = 0;
			for (const auto& entry : std::filesystem::directory_iterator{ FIT_FOLDER, error }) {
				if (!data || entry.path().extension() != ".json") {
					continue;
				}
				std::ifstream     file{ entry.path(), std::ios::binary };
				const std::string text{ std::istreambuf_iterator<char>{ file }, {} };
				const auto        pairs = Fit::ParsePairs(text);
				if (!pairs) {
					REX::WARN("bench: {} isn't a list of pairs", entry.path().filename().string());
					continue;
				}
				for (const auto& [first, second] : *pairs) {
					const auto one = data->LookupForm<RE::BGSMod::Attachment::Mod>(first.second, first.first);
					const auto other = data->LookupForm<RE::BGSMod::Attachment::Mod>(second.second, second.first);
					if (one && other) {
						misfits.insert(std::minmax(one->GetFormID(), other->GetFormID()));
					} else {
						++missing;
					}
				}
			}
			REX::INFO("bench: {} pairs of parts don't go together, {} name parts that are not in the game", misfits.size(), missing);
		}

		// Whether a part doesn't go with one of the gun's other parts. The part in its own slot makes way for it.
		bool Misfit(const RE::BGSMod::Attachment::Mod& a_mod, const RE::ExtraDataList* a_extra)
		{
			const auto parts = a_extra ? a_extra->GetByType<RE::BGSObjectInstanceExtra>() : nullptr;
			if (!parts) {
				return false;
			}
			return std::ranges::any_of(parts->GetIndexData(), [&](const auto& a_part) {
				const auto form = a_part.disabled ? nullptr : RE::TESForm::GetFormByID(a_part.objectID);
				return form && form->Is(RE::ENUM_FORM_ID::kOMOD) &&
				       static_cast<RE::BGSMod::Attachment::Mod*>(form)->attachPoint.keywordIndex != a_mod.attachPoint.keywordIndex &&
				       misfits.contains(std::minmax(a_mod.GetFormID(), a_part.objectID));
			});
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
			if (station == Station::kWeapon) {
				Survey(*menu);
				// Right after another gun is chosen the game still lists the slots of the one before. What the page got
				// now it would draw, and draw again once ListSlots sends the right ones.
				// The first time since the bench opened it goes out anyway, or the page would show what it had last time.
				if (listing && sent) {
					return;
				}
				KeepSlot(*menu);
			}
			std::map<std::uint16_t, std::string> fitted;

			const bool  recipes = station == Station::kRecipes;

			std::string gun, changed, modList, gunList, figure, effects, repair;
			int         core = -1;
			const auto  stock = recipes || station == Station::kPower ? Materials(*menu) : Stock{};
			const auto  shown = recipes ? std::vector<int>{} : Shown(*menu);
			{
				const Items::Writer      writer{ *player };
				const RE::BSAutoReadLock lock{ player->inventoryList->rwLock };
				// A robot's list holds its parts, which aren't in any inventory: there is nothing to look up for them.
				const auto               chosen = recipes || station == Station::kRobot ? Entry{} : EntryAt(*menu, menu->GetSelectedIndex());
				// The copy the game puts the chosen part on, to show what it would do.
				auto&      copy = menu->moddedInventoryItem;
				const bool copied = chosen.item && copy.object == chosen.item->object && copy.stackData;
				if (chosen.item) {
					gun = writer.Describe(*chosen.item, chosen.stackID, *chosen.stack);
					if (station == Station::kWeapon) {
						fitted = Fitted(chosen.stack->extra.get());
					}
					if (copied) {
						changed = writer.Describe(copy, 0, *copy.stackData);
					}
				}

				if (station == Station::kArmor && chosen.item) {
					if (const auto armor = chosen.item->object->As<RE::TESObjectARMO>()) {
						figure = Figure::Person(*player, { armor, copied ? copy.GetInstanceData(0) : chosen.item->GetInstanceData(chosen.stackID) });
					}
				} else if (station == Station::kPower) {
					std::vector<Figure::Piece> pieces;
					for (const auto index : shown) {
						const auto entry = EntryAt(*menu, static_cast<std::uint32_t>(index));
						if (const auto armor = entry.item && entry.item->object ? entry.item->object->As<RE::TESObjectARMO>() : nullptr) {
							const bool changing = copied && entry.item == chosen.item && entry.stackID == chosen.stackID;
							pieces.push_back({ armor, changing ? copy.GetInstanceData(0) : entry.item->GetInstanceData(entry.stackID), changing ? copy.stackData->extra.get() : entry.stack->extra.get() });
						}
					}
					figure = Figure::PowerArmor(pieces);
				} else if (station == Station::kRobot) {
					const auto object = menu->GetCurrentObj();
					const auto robot = object ? object->As<RE::TESNPC>() : nullptr;
					const auto race = robot ? robot->GetFormRace() : nullptr;
					const auto parts = menu->GetObjectInstanceExtra();
					if (race && parts) {
						figure = Figure::Robot(*race, *parts);
					} else if (static bool told = false; !told) {
						told = true;
						REX::WARN("bench: no figure, the robot is a {} and parts are {}", object ? std::to_underlying(object->GetFormType()) : -1, parts ? "there" : "missing");
					}
				}

				for (const auto index : shown) {
					Value entry;
					Member(guns, "entryList").GetElement(static_cast<std::uint32_t>(index), &entry);
					// The list's own text has the tags of sorting mods in front, and only at times. The item's name is without them.
					const auto one = station == Station::kRobot || recipes ? Entry{} : EntryAt(*menu, static_cast<std::uint32_t>(index));
					const auto armor = station == Station::kPower && one.item && one.item->object ? one.item->object->As<RE::TESObjectARMO>() : nullptr;
					const auto own = one.item ? one.item->GetDisplayFullName(one.stackID) : nullptr;
					const auto name = own && *own ? std::string{ own } : Text(entry, "text");
					gunList += std::format("{}{{\"index\":{},\"name\":{},\"slots\":{},\"health\":{:.2f}}}", gunList.empty() ? "" : ",", index, JsonText(name),
						armor ? armor->bipedModelData.bipedObjectSlots : 0, armor && one.stack ? Health(*one.stack) : 1.0f);
				}

				const auto selected = Selected(mods);
				modList = Each(Member(mods, "entryList"), [&](const Value& a_mod, std::uint32_t a_index) {
					const auto  choice = a_index < menu->modChoiceArray.size() ? &menu->modChoiceArray[a_index] : nullptr;
					const auto  mod = choice && !recipes ? choice->mod : nullptr;
					const auto  product = choice && recipes ? choice->object : nullptr;
					std::string own;
					if (product) {
						const auto can = Flag(a_mod, "hasRequired") && choice->recipe ? std::max(CanMake(*choice->recipe, stock), 1u) : 0u;
						own = std::format("\"carried\":{},\"makes\":{},", Carried(*player, *product), can);
						if (static_cast<int>(a_index) == selected) {
							changed = writer.Describe(*product);
							const Items::Row row{ product, nullptr };
							effects = Items::AidEffects({ &row, 1 }, *player);
						}
					}
					const bool misfit = station == Station::kWeapon && mod && chosen.item && !Flag(a_mod, "equipState") && Misfit(*mod, chosen.stack->extra.get());
					if (mod && station == Station::kWeapon && !lengths.empty()) {
						own = std::format("\"key\":{},", JsonText(KeyOf(*const_cast<RE::BGSMod::Attachment::Mod*>(mod))));
					}
					return own + std::format("\"misfit\":{},", misfit) + std::format("\"id\":{},\"name\":{},\"about\":{},\"fitted\":{},\"loose\":{},\"can\":{},\"tagged\":{},\"changes\":[{}],\"perks\":[{}]",
						mod ? mod->GetFormID() : product ? product->GetFormID() : 0, JsonText(Text(a_mod, "text")), JsonText(Text(a_mod, "description")), Flag(a_mod, "equipState"), Flag(a_mod, "hasLooseMod"),
						Flag(a_mod, "hasRequired"), Flag(a_mod, "modTaggedForSearch"),
						mod && chosen.item ? Attachments::Changes(*chosen.item, chosen.stackID, *mod) : "",
						Each(Member(a_mod, "perkData"), [](const Value& a_perk, std::uint32_t) {
							return std::format("\"id\":{:.0f},\"name\":{},\"rank\":{:g},\"locked\":{}", Number(a_perk, "perkID"), JsonText(Text(a_perk, "perkName")), Number(a_perk, "perkRank"), Flag(a_perk, "perkLocked"));
						}));
				});

				if (station == Station::kPower) {
					repair = RepairNeeds(static_cast<RE::PowerArmorModMenu&>(*menu), stock);
					core = Core(*menu);
				}
			}
			auto       slotList = Each(Member(slots, "entryList"), [&](const Value& a_slot, std::uint32_t a_index) {
				return std::format("\"name\":{},\"now\":{},\"count\":{}", JsonText(Text(a_slot, "slotName")), JsonText(Text(a_slot, "text")), a_index < counts.size() ? counts[a_index] : 0);
			});
			int slotAt = Selected(slots);
			if (station == Station::kWeapon) {
				OrderSlots(*menu);
				const auto entries = Member(slots, "entryList");
				const auto names = SlotNames(*menu);
				slotList.clear();
				for (const auto& name : slotOrder) {
					const auto found = std::ranges::find(names, name);
					Value      entry;
					entries.GetElement(static_cast<std::uint32_t>(found - names.begin()), &entry);
					std::string where;
					if (const auto slot = gunSlots.find(name); slot != gunSlots.end()) {
						const auto part = fitted.find(slot->second.point);
						where = std::format(",\"point\":{},\"part\":{},\"spare\":{}", slot->second.point, JsonText(part != fitted.end() ? part->second : std::string{}), JsonText(part != fitted.end() ? std::string{} : slot->second.spare));
					}
					// The model of the part that is being tried, so that its line can follow it.
					const auto tried = Selected(mods);
					if (name == wantedSlot && tried >= 0 && static_cast<std::uint32_t>(tried) < menu->modChoiceArray.size()) {
						if (const auto mod = menu->modChoiceArray[tried].mod) {
							const auto file = static_cast<RE::TESModel*>(mod)->GetModel();
							where += std::format(",\"tried\":{}", JsonText(file ? file : ""));
						}
					}
					slotList += std::format("{}{{\"name\":{},\"now\":{},\"count\":0{}}}", slotList.empty() ? "" : ",", JsonText(name), JsonText(Text(entry, "text")), where);
				}
				const auto chosen = std::ranges::find(slotOrder, std::ranges::contains(slotOrder, wantedSlot) ? wantedSlot : ChosenSlot(*menu));
				slotAt = chosen != slotOrder.end() ? static_cast<int>(chosen - slotOrder.begin()) : -1;
			}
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
				"{{\"station\":\"{}\",\"title\":{},\"color\":[{},{},{}],\"guns\":[{}],\"gun\":{},\"now\":{},\"then\":{},\"slots\":[{}],\"slot\":{},\"mods\":[{}],\"mod\":{},\"needs\":[{}],\"figure\":{},\"effects\":{{{}}},\"card\":[{}],\"repair\":[{}],\"core\":{},\"standing\":{},\"lengths\":{}}}",
				ABOUT[static_cast<std::size_t>(station)].name, JsonText(Title(*menu)),
				color("iHUDColorR:Interface", 18), color("iHUDColorG:Interface", 255), color("iHUDColorB:Interface", 21), gunList, Selected(guns),
				gun.empty() ? "null" : "{" + gun + "}", changed.empty() ? "null" : "{" + changed + "}", slotList, slotAt, modList, Selected(mods), needs,
				figure.empty() ? "null" : "{" + figure + "}", effects, station == Station::kRobot ? GameCard(*menu) : "", repair, core, standing.load(), JsonText(lengths));
			if (static std::string last; last != json) {
				REX::INFO("bench: sent {}", json);
				last = json;
			}
			prisma->InteropCall(view, "showBench", json.c_str());
			sent = true;
		}

		void Hide()
		{
			listing = false;
			sent = false;
			previewing = false;
			closing = 0;
			surveyed.clear();
			built.reset();
			slotOrder.clear();
			wantedSlot.clear();
			wantedGun = -1;
			if (!std::exchange(open, false)) {
				return;
			}
			GameGun::Hide();
			prisma->SuppressVanillaMenu(current.load(), false);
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
				REX::WARN("bench: nothing to build, the chosen part is {} of the list", index);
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
			previewing = false;
			wantedGun = -1;  // the numbers change with the list, see KeepBuilt
			built.reset();
			if (station == Station::kWeapon || station == Station::kArmor) {
				const auto               player = RE::PlayerCharacter::GetSingleton();
				const RE::BSAutoReadLock lock{ player->inventoryList->rwLock };
				const auto               chosen = EntryAt(a_menu, a_menu.GetSelectedIndex());
				const auto&              copy = a_menu.moddedInventoryItem;
				if (chosen.item && copy.object == chosen.item->object && copy.stackData) {
					built = Built{ chosen.item->object, PartsOf(copy.stackData->extra.get()), BUILT_FRAMES };
				}
			}
			Call(a_menu, "ConfirmBuild");
		}

		// Without the game's own question, because the page shows what it takes and has a key for it.
		void Repair(RE::ExamineMenu& a_menu)
		{
			if (!a_menu.GetCanRepairSelectedItem()) {
				prisma->InteropCall(view, "showRefusal", "You can't repair this now");
				return;
			}
			REX::INFO("bench: repair");
			a_menu.repairing = true;  // as the game's own function does before it asks. Building then repairs instead.
			Call(a_menu, "ConfirmBuild");
		}

		// Lists the parts for the chosen slot, or the recipes of the chosen kind.
		void FillMods(RE::ExamineMenu& a_menu)
		{
			// A robot's menu takes its first slot as long as it is where one chooses the part of the body, whatever is
			// selected. Its own page moves on to the slots, so do the same.
			if (station == Station::kRobot && Flag(a_menu.menuObj, "inventoryLevel")) {
				const auto slot = Selected(Member(a_menu.menuObj, "ModSlotListObject"));
				const bool moved = a_menu.menuObj.Invoke("InventoryModeToSlotsMode");
				Select(a_menu, "ModSlotListObject", slot);
				if (!moved || Flag(a_menu.menuObj, "inventoryLevel")) {
					REX::WARN("bench: the robot menu stays on its first slot (called: {})", moved);
				}
			}
			const auto       mods = Member(a_menu.menuObj, "ModListObject");
			const std::array arguments{ Member(mods, "entryList"), mods };
			Call(a_menu, "FillModPartArray", arguments);
		}

		void ToGun(RE::ExamineMenu& a_menu, int a_index)
		{
			if (Select(a_menu, "InventoryListObject", a_index)) {
				if (wantedGun != a_index) {
					wantedGun = a_index;
					gunTries = GUN_TRIES;
				}
				gunsThen = Member(Member(a_menu.menuObj, "InventoryListObject"), "entryList").GetArraySize();
				Call(a_menu, "SwitchBaseItem");
				Select(a_menu, "ModSlotListObject", 0);
				FillMods(a_menu);
				listing = true;
			}
		}

		// About 0.1 s after opening, the menu chooses an item by itself, often another one than ours (seen in the logs).
		// Then the page would show one gun while the picture, the parts and building go by the other. A list of another
		// length has other numbers, as after building, so then nothing is known.
		bool GunMoved(const RE::ExamineMenu& a_menu)
		{
			const auto list = Member(a_menu.menuObj, "InventoryListObject");
			const auto entries = Member(list, "entryList");
			return wantedGun >= 0 && entries.IsArray() && entries.GetArraySize() == gunsThen && Selected(list) != wantedGun;
		}

		// This looks every frame for a while after building.
		void KeepBuilt()
		{
			const auto menu = Menu();
			if (!open || !menu || !built || --built->frames <= 0) {
				built.reset();
				return;
			}
			if (menu->queueItemHighlight || menu->invInterface.entriesInvalid) {
				return;
			}
			const auto list = Member(menu->menuObj, "InventoryListObject");
			const auto selected = Selected(list);
			int        found = -1;
			{
				const auto               player = RE::PlayerCharacter::GetSingleton();
				const RE::BSAutoReadLock lock{ player->inventoryList->rwLock };
				for (std::uint32_t i = 0; i < menu->invInterface.stackedEntries.size(); ++i) {
					const auto entry = EntryAt(*menu, i);
					if (entry.item && entry.item->object == built->object && PartsOf(entry.stack->extra.get()) == built->parts) {
						found = static_cast<int>(i);
						if (found == selected) {
							break;  // of two alike, the one the menu is at
						}
					}
				}
			}
			if (found >= 0 && found != selected) {
				REX::INFO("bench: after building the menu is at item {}, chose the built one, {}", selected, found);
				ToGun(*menu, found);
				Send();
			}
		}

		void KeepGun()
		{
			const auto menu = Menu();
			if (!open || !menu || menu->queueItemHighlight || gunTries <= 0 || !GunMoved(*menu)) {
				return;
			}
			REX::INFO("bench: the menu went to item {} by itself, chose {} once more", Selected(Member(menu->menuObj, "InventoryListObject")), wantedGun);
			--gunTries;
			previewing = false;
			ToGun(*menu, wantedGun);
			Send();
		}

		// The game lists the slots of what was chosen only once its model has loaded, so until then the page has none
		// or those of the piece before. This looks every frame.
		void ListSlots()
		{
			const auto menu = Menu();
			if (!open || !menu || !listing || menu->queueItemHighlight) {
				return;
			}
			listing = false;
			// Before this lists the chosen slot's parts, which sets the game loading again.
			if (station == Station::kWeapon) {
				Survey(*menu);
			}
			const auto slot = Selected(Member(menu->menuObj, "ModSlotListObject"));
			if (station == Station::kWeapon && !wantedSlot.empty() && ToSlot(*menu, wantedSlot)) {
				Send();
				return;
			}
			if (Select(*menu, "ModSlotListObject", std::max(slot, 0)) || Select(*menu, "ModSlotListObject", 0)) {
				FillMods(*menu);
				if (station == Station::kWeapon) {
					wantedSlot = ChosenSlot(*menu);  // before the list is sorted again
					if (HiddenSlot(wantedSlot)) {
						const auto names = SlotNames(*menu);
						const auto shown = std::ranges::find_if(names, [](const std::string& a_name) { return !HiddenSlot(a_name); });
						if (shown != names.end()) {
							wantedSlot = *shown;
							ToSlot(*menu, wantedSlot);
						}
					}
				}
			}
			Send();
		}

		void WatchSlot()
		{
			if (const auto menu = Menu(); open && menu && KeepSlot(*menu)) {
				REX::INFO("bench: the list was sorted again, chose {} once more", wantedSlot);
				Send();
			}
		}

		// Leaving while the menu is still loading a model leaves the player stuck at the bench: the menu isn't cleaned
		// up, and it is its cleanup that stands the player up. So the page stays until the model is there, then the
		// menu closes the way it does when the player says yes to leaving. This looks every frame.
		void Leave()
		{
			const auto menu = Menu();
			if (!open || closing <= 0) {
				return;
			}
			if (!menu) {
				Hide();
				return;
			}
			const bool loaded = station == Station::kRecipes || (!menu->queueItemHighlight && menu->GetCurrent3DLoaded());
			// The page also stays until the player has finished sitting down to the bench: closing before that shows
			// the animation of starting to use it.
			const auto sit = SitState();
			const bool arriving = sit == static_cast<int>(RE::SIT_SLEEP_STATE::kWantToSit) || sit == static_cast<int>(RE::SIT_SLEEP_STATE::kWaitingForSitAnim);
			quiet = loaded && !arriving ? quiet + 1 : 0;
			if (--closing > 0 && quiet < CLOSE_QUIET) {
				return;
			}
			REX::INFO("bench: leaving after {} frames, the model {}, sit state {}", CLOSE_WAIT - closing, loaded ? "loaded" : "still loading", sit);
			Hide();
			// One of the references is this function's own.
			REX::INFO("bench: closing menu {:X}, {} other references, sit state {}, thread {}", reinterpret_cast<std::uintptr_t>(menu.get()),
				menu->GetRefCount() - 1, SitState(), REX::W32::GetCurrentThreadId());
			watched = menu.get();
			report = REPORT_AFTER;
			CloseMenu(*menu);
		}

		void Report()
		{
			const auto menu = watched.load();
			// Not read through: the power armor station has a destructor that our hooks don't see, so the menu may be gone.
			REX::INFO("bench: after leaving, the menu is {} ({:X}), sit state {}", menu ? "not seen destroyed" : "destroyed", reinterpret_cast<std::uintptr_t>(menu), SitState());
		}

		// Goes through the kinds once to count their recipes, and stops at the first.
		void ToFirstKind(RE::ExamineMenu& a_menu)
		{
			counts.clear();
			const auto kinds = Member(Member(a_menu.menuObj, "ModSlotListObject"), "entryList").GetArraySize();
			for (std::uint32_t i = 0; i < kinds && Select(a_menu, "ModSlotListObject", static_cast<int>(i)); ++i) {
				FillMods(a_menu);
				counts.push_back(Member(Member(a_menu.menuObj, "ModListObject"), "entryList").GetArraySize());
			}
			if (Select(a_menu, "ModSlotListObject", 0)) {
				FillMods(a_menu);
			}
		}

		// The gun in hand or what is worn, else the first one.
		void ToFirstGun(RE::ExamineMenu& a_menu)
		{
			const auto guns = Shown(a_menu);
			const auto entries = Member(Member(a_menu.menuObj, "InventoryListObject"), "entryList");
			const auto held = std::ranges::find_if(guns, [&](int a_index) {
				Value entry;
				return entries.GetElement(static_cast<std::uint32_t>(a_index), &entry) && Flag(entry, "equipState");
			});
			if (!guns.empty()) {
				ToGun(a_menu, held != guns.end() ? *held : guns.front());
			}
		}

		// "gun 3", "slot 2", "mod 4", "revert", "tag", "build", "repair", "state", "own" or "close"
		void OnBench(const char* a_text, void*)
		{
			const auto menu = Menu();
			if (!open || closing > 0 || !menu || !a_text) {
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
				quiet = 0;
				closing = CLOSE_WAIT;
				return;
			}
			if (what == "own") {
				// Standing there would be no way out of the game's menu, so this leaves instead.
				if (standing) {
					quiet = 0;
					closing = CLOSE_WAIT;
					return;
				}
				Hide();
				return;
			}
			GameGun::Asked(text);
			if (what != "state") {
				REX::INFO("bench: asked {}", text);
			}
			if (what == "gun" || what == "slot" || what == "revert") {
				previewing = false;
			}
			if (what == "gun") {
				built.reset();  // another one is wanted now
			}
			// The parts and building go by the menu's choice. For another gun than the page shows, that would be wrong.
			if (what != "gun" && GunMoved(*menu)) {
				REX::WARN("bench: {} left out, the menu is at another item", text);
				gunTries = GUN_TRIES;
				return;
			}
			KeepSlot(*menu);
			if (what == "gun") {
				wantedSlot.clear();
				ToGun(*menu, index);
			} else if (what == "slot" && station == Station::kWeapon) {
				if (index >= 0 && index < static_cast<int>(slotOrder.size())) {
					wantedSlot = slotOrder[index];
					ToSlot(*menu, wantedSlot);
				}
			} else if (what == "slot" && Select(*menu, "ModSlotListObject", index)) {
				FillMods(*menu);
			} else if (what == "mod" && Select(*menu, "ModListObject", index)) {
				Value list;
				menu->uiMovie->CreateArray(&list);
				const std::array arguments{ Value{ index }, list };
				previewing = true;
				Call(*menu, "SwitchMod", arguments);
				Call(*menu, "UpdateRequirements");
			} else if (what == "revert") {
				Call(*menu, "RevertChanges");
			} else if (what == "tag") {
				Call(*menu, "ToggleFavoriteMod");
			} else if (what == "build") {
				Build(*menu);
			} else if (what == "repair" && station == Station::kPower) {
				Repair(*menu);
			}
			Send();
		}

		void OnModels(const char* a_text, void*)
		{
			if (open && a_text) {
				prisma->InteropCall(view, "showModels", Models::Prepare(a_text).c_str());
			}
		}

		void OnArt(const char* a_text, void*)
		{
			if (const auto json = open && a_text ? Models::Art(a_text) : std::string{}; !json.empty()) {
				prisma->InteropCall(view, "showArt", json.c_str());
			}
		}

		void OnPageReady(PrismaView a_view)
		{
			prisma->RegisterConsoleCallback(a_view, [](PrismaView, PRISMA_UI_API::ConsoleMessageLevel, const char* a_message) {
				REX::INFO("bench page: {}", a_message ? a_message : "");
			});
			prisma->BindGameThreadUIEvent(a_view, "gameBench", OnBench, nullptr);
			prisma->BindGameThreadUIEvent(a_view, "gameModels", OnModels, nullptr);
			prisma->BindGameThreadUIEvent(a_view, "gameArt", OnArt, nullptr);
			GameGun::Bind(*prisma, a_view);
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
			const auto name = std::string_view{ current.load() };
			const auto list = Member(Member(menu->menuObj, name == MENUS[3] ? "ModSlotListObject" : "InventoryListObject"), "entryList");
			// At a robot workbench the game may first ask which robot, or say that there is none.
			if (RE::UI::GetSingleton()->GetMenuOpen<RE::ExamineConfirmMenu>()) {
				return;
			}
			if (!menu->initialized || !list.IsArray() || (name != MENUS[0] && list.GetArraySize() == 0)) {
				if (--tries == 0) {
					REX::WARN("bench: {} didn't get ready, so it stays", name);
					if (standing) {
						CloseMenu(*menu);
					}
				}
				return;
			}
			const auto waited = MAX_TRIES - tries.exchange(0);
			station = StationOf(*menu);
			if (!enabled.contains(station) || !pageReady || !prisma->IsValid(view) || prisma->IsAnyPanelVisible(view)) {
				REX::INFO("bench: the game's own {} stays", name);
				if (standing) {
					CloseMenu(*menu);
				}
				return;
			}
			prisma->Show(view);
			if (!prisma->Focus(view, false)) {
				REX::ERROR("bench: PrismaUI did not give the page the keyboard and mouse");
				prisma->Hide(view);
				if (standing) {
					CloseMenu(*menu);
				}
				return;
			}
			prisma->SuppressVanillaMenu(current.load(), true);
			open = true;
			REX::INFO("bench: opened for {} after {} frames", name, waited);
			if (station == Station::kWeapon || station == Station::kArmor) {
				GameGun::Open(station == Station::kArmor);
			}
			if (station == Station::kRecipes) {
				ToFirstKind(*menu);
			} else {
				counts.clear();
				ToFirstGun(*menu);
			}
			Send();
		}
	}

	void Start(PRISMA_UI_API::IVPrismaUI11& a_prisma)
	{
		std::string on;
		for (std::size_t i = 0; i < ABOUT.size(); ++i) {
			if (REX::W32::GetPrivateProfileIntA("Workbench", ABOUT[i].setting, 0, INI_FILE) != 0) {
				enabled.insert(static_cast<Station>(i));
				on += std::format(" {}", ABOUT[i].name);
			}
		}
		if (!enabled.empty()) {
			prisma = &a_prisma;
		}
		REX::INFO("bench: our own stations:{}", on.empty() ? " none" : on);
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
		// Once only: a second time our hooks would take themselves for the game's and call themselves without end.
		static bool hooked = false;
		if (std::exchange(hooked, true)) {
			return;
		}
		REL::Relocation<std::uintptr_t> vtable{ RE::ExamineMenu::VTABLE[0] };
		destroy = reinterpret_cast<decltype(destroy)>(vtable.write_vfunc(0x0, Destroy));
		REL::Relocation<std::uintptr_t> cooking{ RE::VTABLE::CookingMenu[0] };
		destroyCooking = reinterpret_cast<decltype(destroyCooking)>(cooking.write_vfunc(0x0, DestroyCooking));
		openStanding = REX::W32::GetPrivateProfileIntA("Workbench", "bOpenStanding", 0, INI_FILE) != 0;
		if (openStanding) {
			REL::Relocation<std::uintptr_t> furniture{ RE::TESFurniture::VTABLE[0] };
			activate = reinterpret_cast<decltype(activate)>(furniture.write_vfunc(0x40, Activate));
		}
		LoadMisfits();
		LoadLengths();
		GameGun::Install();
	}

	void Update()
	{
		GameGun::Update();
		if (tries > 0) {
			F4SE::GetTaskInterface()->AddTask(Open);
		}
		if (closing > 0) {
			F4SE::GetTaskInterface()->AddTask(Leave);
		}
		if (report > 0 && --report == 0) {
			F4SE::GetTaskInterface()->AddTask(Report);
		}
		if (listing) {
			F4SE::GetTaskInterface()->AddTask(ListSlots);
		}
		if (built) {
			F4SE::GetTaskInterface()->AddTask(KeepBuilt);
		}
		if (open && station == Station::kWeapon) {
			F4SE::GetTaskInterface()->AddTask(WatchSlot);
		}
		if (open && wantedGun >= 0 && gunTries > 0) {
			F4SE::GetTaskInterface()->AddTask(KeepGun);
		}
	}

	void MenuChanged(std::string_view a_menu, bool a_opening)
	{
		const auto known = std::ranges::find(MENUS, a_menu);
		if (!prisma || known == MENUS.end()) {
			return;
		}
		if (a_opening) {
			current = *known;
			tries = MAX_TRIES;
		} else {
			tries = 0;
			standing = false;
			F4SE::GetTaskInterface()->AddTask(Hide);
		}
	}
}
