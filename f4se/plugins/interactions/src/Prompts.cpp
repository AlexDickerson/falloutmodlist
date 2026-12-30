#include "Prompts.h"

#include "Rules.h"
#include "Settings.h"

namespace Prompts
{
	namespace
	{
		using Rules::Prompt;

		constexpr std::string_view GAME_FILE{ "Fallout4.esm" };

		RE::BGSPerk*    perk{ nullptr };       // ours
		RE::BGSPerk*    bottlePerk{ nullptr };  // the game's own, which fills bottles in survival mode
		RE::BGSKeyword* food{ nullptr };
		RE::BGSKeyword* ashPile{ nullptr };
		std::array<RE::BGSKeyword*, 4> drinks{};

		std::array<std::atomic<bool>, std::to_underlying(Prompt::kTotal)> on;
		std::atomic<bool>                                                 fillOn{ true };

		// As far as we use it. Checked in a disassembly of 1.10.163.
		struct ActivateChoice
		{
			std::byte     pad00[0x10];
			std::uint16_t fragment;  // 10, the number of the entry
		};
		static_assert(offsetof(ActivateChoice, fragment) == 0x10);

		struct Entry
		{
			std::uintptr_t    vtable;       // 00
			std::uint8_t      rank;         // 08
			std::uint8_t      priority;     // 09
			std::uint8_t      pad0A[6];     // 0A
			std::uint8_t      entryPoint;   // 10
			std::uint8_t      function;     // 11
			std::uint8_t      tabs;         // 12
			ActivateChoice*   choice;       // 18
			RE::TESCondition* conditions;   // 20, one for each tab
			RE::BGSPerk*      perk;         // 28
		};
		static_assert(offsetof(Entry, choice) == 0x18 && offsetof(Entry, perk) == 0x28);

		Entry* trade{ nullptr };  // our entry for Prompt::kTrade

		constexpr std::uint8_t ACTIVATE{ 0x0E };
		constexpr std::uint8_t ADD_CHOICE{ 0x09 };

		bool IsOurs(const Entry& a_entry) { return a_entry.entryPoint == ACTIVATE && a_entry.function == ADD_CHOICE && a_entry.choice; }

		Prompt PromptFor(const RE::AlchemyItem& a_item)
		{
			const bool drink = std::ranges::any_of(drinks, [&](const RE::BGSKeyword* a_keyword) { return a_keyword && a_item.HasKeyword(a_keyword); });
			return Rules::PromptFor(Rules::KindOfAid(food && a_item.HasKeyword(food), drink));
		}

		constexpr std::uint32_t HARVESTED{ 1u << 13 };

		// The perk's own conditions only cover what is said here: what kind of thing it is, and whether the prompt is on.
		bool Fits(Prompt a_prompt, RE::TESObjectREFR& a_target)
		{
			const auto base = a_target.GetObjectReference();
			if (a_prompt >= Prompt::kTotal || !base || !on[std::to_underlying(a_prompt)].load(std::memory_order_relaxed)) {
				return false;
			}
			switch (base->GetFormType()) {
			case RE::ENUM_FORM_ID::kWEAP:
			case RE::ENUM_FORM_ID::kARMO:
				return a_prompt == Prompt::kEquip;
			case RE::ENUM_FORM_ID::kALCH:
				return a_prompt == PromptFor(static_cast<const RE::AlchemyItem&>(*base));
			case RE::ENUM_FORM_ID::kFLOR:
				{
					const auto item = static_cast<const RE::TESFlora&>(*base).produceItem;
					return item && item->Is(RE::ENUM_FORM_ID::kALCH) && (a_target.formFlags & HARVESTED) == 0 &&
					       a_prompt == PromptFor(static_cast<const RE::AlchemyItem&>(*item));
				}
			case RE::ENUM_FORM_ID::kBOOK:
				// Quests wait until their note is read, so those keep only the game's prompt.
				return a_prompt == Prompt::kTake && !(a_target.extraList && a_target.extraList->HasType(RE::EXTRA_DATA_TYPE::kAliasInstanceArray));
			case RE::ENUM_FORM_ID::kCONT:
				return a_prompt == Prompt::kFromList;
			case RE::ENUM_FORM_ID::kACTI:
				return a_prompt == Prompt::kFromList && ashPile && static_cast<const RE::TESObjectACTI&>(*base).HasKeyword(ashPile);
			case RE::ENUM_FORM_ID::kNPC_:
				return a_target.IsDead(false) ? a_prompt == Prompt::kFromList : a_prompt == Prompt::kTrade || a_prompt == Prompt::kInventory;
			default:
				return false;
			}
		}

		// Asked for every perk entry of everybody, so it has to be quick.
		struct EvaluateConditions
		{
			static bool Hook(Entry* a_entry, std::uint32_t a_count, void** a_args, void* a_params)
			{
				if (a_entry->perk == perk && a_entry->perk && IsOurs(*a_entry)) {
					const auto form = a_count > 1 && a_args && a_args[1] ? *static_cast<RE::TESForm**>(a_args[1]) : nullptr;
					const auto target = form ? form->IsReference() : nullptr;
					const auto prompt = static_cast<Prompt>(a_entry->choice->fragment);
					if (!target || !Fits(prompt, *target)) {
						return false;
					}
					// With Trade and Inventory on the same person the game showed neither, so Trade goes first.
					if (prompt == Prompt::kInventory && trade && Fits(Prompt::kTrade, *target) && original(trade, a_count, a_args, a_params)) {
						return false;
					}
				} else if (a_entry->perk == bottlePerk && a_entry->perk && !fillOn.load(std::memory_order_relaxed)) {
					return false;
				}
				return original(a_entry, a_count, a_args, a_params);
			}

			static inline REL::Relocation<decltype(&Hook)> original;
		};

		// ---- what a press does

		using Stack = RE::BGSInventoryItem::Stack;

		// How many of each stack the player has. The addresses are only compared.
		using Snapshot = std::unordered_map<const Stack*, std::uint32_t>;

		Snapshot Look(RE::PlayerCharacter& a_player)
		{
			Snapshot snapshot;
			if (const auto list = a_player.inventoryList) {
				const RE::BSAutoReadLock lock{ list->rwLock };
				for (const auto& item : list->data) {
					for (auto stack = item.stackData.get(); stack; stack = stack->nextStack.get()) {
						snapshot.emplace(stack, stack->GetCount());
					}
				}
			}
			return snapshot;
		}

		struct Arrival
		{
			RE::TESBoundObject* object{ nullptr };
			std::uint32_t       stack{ 0 };
		};

		// What the player has more of than before and can use. A gun brings its loose ammo, which stays in the bag.
		Arrival Arrived(RE::PlayerCharacter& a_player, const Snapshot& a_before)
		{
			if (const auto list = a_player.inventoryList) {
				const RE::BSAutoReadLock lock{ list->rwLock };
				for (const auto& item : list->data) {
					if (!item.object || !(item.object->Is(RE::ENUM_FORM_ID::kWEAP) || item.object->Is(RE::ENUM_FORM_ID::kARMO) || item.object->Is(RE::ENUM_FORM_ID::kALCH))) {
						continue;
					}
					std::uint32_t index = 0;
					for (auto stack = item.stackData.get(); stack; stack = stack->nextStack.get(), ++index) {
						const auto was = a_before.find(stack);
						if (stack->GetCount() > (was != a_before.end() ? was->second : 0)) {
							return { item.object, index };
						}
					}
				}
			}
			return {};
		}

		// The game's model behind the quick loot list. Checked in a disassembly of 1.10.163.
		struct QuickLoot
		{
			std::uintptr_t              vtable;      // 000
			std::byte                   pad008[0x40];
			RE::QuickContainerStateData state;       // 048
			std::byte                   pad100[0x120];
			std::uint32_t               count;       // 220
			std::byte                   pad224[0x50];
			std::int32_t                selected;    // 274

			static QuickLoot* Get()
			{
				static const REL::Relocation<std::byte**> holder{ REL::ID(910584) };
				const auto                                list = *holder ? reinterpret_cast<QuickLoot*>(*holder + 0x38) : nullptr;
				if (!list || list->vtable != RE::VTABLE::HUDQuickContainerDataModel[0].address()) {
					REX::ERROR("the quick loot list isn't where it should be, so nothing is taken from it");
					return nullptr;
				}
				return list;
			}

			// What the game does for its own Transfer button: the sound, the theft and the whole stack.
			void Take()
			{
				static const REL::Relocation<void (*)(QuickLoot*)> take{ REL::ID(1401485) };
				take(this);
			}
		};
		static_assert(offsetof(QuickLoot, state) == 0x48 && offsetof(QuickLoot, count) == 0x220 && offsetof(QuickLoot, selected) == 0x274);

		struct Press
		{
			Prompt              prompt;
			RE::ObjectRefHandle target;
		};

		std::mutex         lock;
		std::vector<Press> presses;

		// Things can arrive a moment after they are picked up.
		struct Waiting
		{
			Snapshot before;
			int      frames{ 0 };
		};
		std::optional<Waiting> waiting;

		void Use(RE::PlayerCharacter& a_player, const Arrival& a_item)
		{
			const RE::BGSObjectInstance object{ a_item.object, nullptr };
			const auto                  manager = RE::ActorEquipManager::GetSingleton();
			const bool                  done = manager && manager->EquipObject(&a_player, object, a_item.stack, 1, nullptr, false, false, true, false, false);
			REX::INFO("  {:08X}, stack {}: {}", a_item.object->GetFormID(), a_item.stack, done ? "used" : "the game refused it, so it stays in the bag");
		}

		// The console's own command for it. Calling the Papyrus method only works on someone who already has a script
		// object in the game's script machine, which a trader may not have.
		void Console(const RE::TESObjectREFR& a_actor, std::string_view a_command)
		{
			RE::Console::ExecuteCommand(std::format("{:08X}.{}", a_actor.GetFormID(), a_command).c_str());
		}

		void Handle(RE::PlayerCharacter& a_player, const Press& a_press)
		{
			const auto target = a_press.target.get();
			if (!target || target->IsDeleted() || target->IsDisabled()) {
				return;
			}
			REX::INFO("prompt {} on {:08X}", std::to_underlying(a_press.prompt), target->GetFormID());
			switch (a_press.prompt) {
			case Prompt::kTrade:
				Console(*target, "showbartermenu");
				break;
			case Prompt::kInventory:
				Console(*target, "openactorcontainer 1");
				break;
			case Prompt::kTake:
				a_player.PickUpObject(target.get(), 1, true);
				break;
			case Prompt::kFromList:
				{
					const auto list = QuickLoot::Get();
					if (!list) {
						break;
					}
					const auto mode = list->state.mode.get();
					const bool loots = mode == RE::QuickContainerMode::kLoot || mode == RE::QuickContainerMode::kStealing;
					if (!loots || list->count == 0 || list->selected < 0 || static_cast<std::uint32_t>(list->selected) >= list->count) {
						REX::INFO("  nothing selected: mode {}, row {} of {}", std::to_underlying(mode), list->selected, list->count);
						break;
					}
					waiting = { Look(a_player) };
					list->Take();
				}
				break;
			default:
				waiting = { Look(a_player) };
				// The game's own way to pick something up, with its rules for theft and the scripts on it.
				target->ActivateRef(&a_player, nullptr, 1, false, false, false);
				break;
			}
		}

		// The game sends this for each choice of a perk, also for its own scripts.
		class PressSink : public RE::BSTEventSink<RE::TESPerkEntryRunEvent>
		{
			RE::BSEventNotifyControl ProcessEvent(const RE::TESPerkEntryRunEvent& a_event, RE::BSTEventSource<RE::TESPerkEntryRunEvent>*) override
			{
				if (perk && a_event.perkFormID == perk->GetFormID() && a_event.targetRef && a_event.perkOwnerRef.get() == RE::PlayerCharacter::GetSingleton() &&
					a_event.perkEntryID < std::to_underlying(Prompt::kTotal)) {
					const std::scoped_lock guard{ lock };
					presses.push_back({ static_cast<Prompt>(a_event.perkEntryID), a_event.targetRef->GetHandle() });
				}
				return RE::BSEventNotifyControl::kContinue;
			}
		};

		// The game fills bottles only in survival mode. Its perk asks for that first, then for a bottle and for water.
		void OpenBottlePerk()
		{
			if (!bottlePerk) {
				REX::ERROR("the game's perk for filling bottles is missing");
				return;
			}
			std::uint32_t removed = 0;
			for (const auto pointer : bottlePerk->perkEntries) {
				const auto entry = reinterpret_cast<Entry*>(pointer);
				if (!entry || !IsOurs(*entry) || !entry->conditions || entry->tabs == 0) {
					continue;
				}
				auto& head = entry->conditions[0].head;
				if (head && head->data.functionData.function.get() == RE::SCRIPT_OUTPUT::kScript_GetGlobalValue) {
					head = head->next;  // not freed: a few bytes, once per game start
					++removed;
				}
			}
			REX::INFO("filling bottles: {} conditions on survival mode removed", removed);
		}
	}

	void ReadSettings()
	{
		const auto set = [](Prompt a_prompt, bool a_on) { on[std::to_underlying(a_prompt)] = a_on; };
		set(Prompt::kEquip, Settings::Read("Prompts", "bEquip"));
		const bool consume = Settings::Read("Prompts", "bConsume");
		set(Prompt::kEat, consume);
		set(Prompt::kDrink, consume);
		set(Prompt::kUse, consume);
		set(Prompt::kTake, Settings::Read("Prompts", "bTake"));
		set(Prompt::kFromList, Settings::Read("Prompts", "bFromList"));
		set(Prompt::kTrade, Settings::Read("Prompts", "bTrade"));
		set(Prompt::kInventory, Settings::Read("Prompts", "bInventory"));
		fillOn = Settings::Read("Prompts", "bFillBottle");
	}

	bool Install()
	{
		const auto data = RE::TESDataHandler::GetSingleton();
		perk = data->LookupForm<RE::BGSPerk>(0x800, "IronManInteractions.esp");
		if (!perk) {
			REX::ERROR("IronManInteractions.esp isn't loaded, so there are no prompts");
			return false;
		}
		bottlePerk = data->LookupForm<RE::BGSPerk>(0x249F55, GAME_FILE);
		food = data->LookupForm<RE::BGSKeyword>(0x055ECC, GAME_FILE);
		ashPile = data->LookupForm<RE::BGSKeyword>(0x18FB4B, GAME_FILE);
		constexpr std::array<RE::TESFormID, 4> DRINKS{ 0x0F4AEC, 0x0F4AED, 0x10C416, 0x249F30 };  // drink, water, alcohol, Nuka-Cola
		std::ranges::transform(DRINKS, drinks.begin(), [&](RE::TESFormID a_id) { return data->LookupForm<RE::BGSKeyword>(a_id, GAME_FILE); });

		for (const auto pointer : perk->perkEntries) {
			const auto entry = reinterpret_cast<Entry*>(pointer);
			if (entry && IsOurs(*entry) && entry->choice->fragment == std::to_underlying(Prompt::kTrade)) {
				trade = entry;
			}
		}
		if (!trade) {
			REX::ERROR("the Trade entry is missing from IronManInteractions.esp");
		}

		OpenBottlePerk();
		REL::Relocation<std::uintptr_t> vtable{ RE::VTABLE::BGSEntryPointPerkEntry[0] };
		EvaluateConditions::original = vtable.write_vfunc(0x0, EvaluateConditions::Hook);
		static PressSink sink;
		RE::TESPerkEntryRunEvent::GetEventSource()->RegisterSink(&sink);
		REX::INFO("prompts ready, {} entries", perk->perkEntries.size());
		return true;
	}

	void Forget()
	{
		const std::scoped_lock guard{ lock };
		presses.clear();
		waiting.reset();
	}

	void GivePerks(RE::PlayerCharacter& a_player)
	{
		for (const auto each : { perk, bottlePerk }) {
			if (each && a_player.GetPerkRank(each) == 0) {
				a_player.AddPerk(each);
				REX::INFO("gave the player perk {:08X}, now rank {}", each->GetFormID(), a_player.GetPerkRank(each));
			}
		}
	}

	void Update(RE::PlayerCharacter& a_player)
	{
		if (waiting) {
			constexpr int PATIENCE{ 30 };
			if (const auto item = Arrived(a_player, waiting->before); item.object) {
				waiting.reset();
				Use(a_player, item);
			} else if (++waiting->frames > PATIENCE) {
				REX::INFO("  nothing to use arrived");
				waiting.reset();
			}
			return;
		}
		std::vector<Press> now;
		{
			const std::scoped_lock guard{ lock };
			now.swap(presses);
		}
		if (!now.empty()) {
			Handle(a_player, now.front());  // a second press in the same frame would only be a mistake
		}
	}
}
