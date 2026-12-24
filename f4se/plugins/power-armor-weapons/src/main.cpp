#include <Startup.h>

namespace
{
	constexpr std::string_view PLUGIN_FILE{ "PowerArmorWeapons.esp" };
	constexpr RE::TESFormID    WEAPONS_ID{ 0x800 };
	constexpr RE::TESFormID    RACES_ID{ 0x801 };

	const RE::BGSListForm* restricted{ nullptr };
	const RE::BGSListForm* races{ nullptr };

	// Who the rule applies to. Read on the main thread, used by combat threads too.
	struct Settings
	{
		std::atomic_bool player{ true };
		std::atomic_bool companions{ true };
		std::atomic_bool npcs{ true };

		// MCM's own layout: shipped defaults, then what the player changed. Works without MCM.
		void Load()
		{
			const auto read = [](const char* a_key) {
				const auto value = REX::W32::GetPrivateProfileIntA("Restrict", a_key, 1, ".\\Data\\MCM\\Config\\PowerArmorWeapons\\settings.ini");
				return REX::W32::GetPrivateProfileIntA("Restrict", a_key, static_cast<std::int32_t>(value), ".\\Data\\MCM\\Settings\\PowerArmorWeapons.ini") != 0;
			};
			player = read("bPlayer");
			companions = read("bCompanions");
			npcs = read("bNPCs");
			REX::INFO("restricted: player {}, companions {}, other NPCs {}", player.load(), companions.load(), npcs.load());
		}
	};
	Settings settings;

	bool IsRestricted(const RE::TESForm* a_form)
	{
		return restricted && a_form && restricted->ContainsItem(a_form);
	}

	// Whether the rule stops this actor from using restricted weapons right now.
	bool IsBarred(const RE::Actor& a_actor)
	{
		if (&a_actor == RE::PlayerCharacter::GetSingleton()) {
			return settings.player && !RE::PowerArmor::ActorInPowerArmor(a_actor);
		}

		// The flag Papyrus IsPlayerTeammate reads.
		const bool teammate = (a_actor.niFlags.flags & (1u << 26)) != 0;
		if (!(teammate ? settings.companions : settings.npcs)) {
			return false;
		}

		// Only listed races, so super mutants, robots and creatures keep their weapons.
		const auto race = a_actor.GetRace();
		return race && races && races->ContainsItem(race) && !RE::PowerArmor::ActorInPowerArmor(a_actor);
	}

	// Limits retries, in case an unequip takes a moment or something keeps giving the weapon back.
	bool RecentlyEnforced(const RE::Actor& a_actor)
	{
		using Clock = std::chrono::steady_clock;
		static std::unordered_map<RE::TESFormID, Clock::time_point> last;  // main thread only

		const auto now = Clock::now();
		std::erase_if(last, [&](const auto& a_entry) { return now - a_entry.second > std::chrono::seconds(2); });
		return !last.try_emplace(a_actor.GetFormID(), now).second;
	}

	// Actors holding a restricted weapon. The game announces an equip, but not leaving power armor,
	// so they are checked again until they put it away.
	std::vector<RE::ActorHandle> watched;  // main thread only
	std::atomic_bool             isWatching{ false };

	// Takes a restricted weapon out of the actor's hands if they may not use it.
	// Returns whether they are still holding one.
	bool Enforce(RE::Actor& a_actor)
	{
		const auto manager = RE::ActorEquipManager::GetSingleton();
		const auto process = a_actor.currentProcess;
		if (!manager || !process || !process->middleHigh || a_actor.IsDead(false)) {
			return false;
		}

		std::vector<RE::EquippedItem> found;
		{
			const RE::BSAutoLock lock{ process->middleHigh->equippedItemsLock };
			for (const auto& equipped : process->middleHigh->equippedItems) {
				if (IsRestricted(equipped.item.object)) {
					found.push_back(equipped);
				}
			}
		}

		if (found.empty()) {
			return false;
		}

		if (!IsBarred(a_actor) || RecentlyEnforced(a_actor)) {
			return true;
		}

		for (const auto& equipped : found) {
			// The arguments Papyrus UnequipItem uses. Queued, so it is safe on any thread.
			manager->UnequipObject(&a_actor, &equipped.item, 1, equipped.equipSlot, static_cast<std::uint32_t>(-1), true, false, true, false, nullptr);
			REX::INFO("unequipped {:08X} from {:08X}: not in power armor", equipped.item.object->GetFormID(), a_actor.GetFormID());
		}

		if (&a_actor == RE::PlayerCharacter::GetSingleton()) {
			RE::SendHUDMessage::ShowHUDMessage("Heavy weapon has been unequipped.", nullptr, true, true);
		}
		return true;
	}

	void EnforceAndWatch(const RE::ActorHandle& a_handle)
	{
		const auto actor = a_handle.get();
		if (actor && Enforce(*actor) && std::ranges::find(watched, a_handle) == watched.end()) {
			watched.push_back(a_handle);
			isWatching = true;
		}
	}

	void CheckWatched()
	{
		std::erase_if(watched, [](const auto& a_handle) {
			const auto actor = a_handle.get();
			return !actor || !Enforce(*actor);
		});
		isWatching = !watched.empty();
	}

	void QueueEnforce(RE::Actor* a_actor)
	{
		F4SE::GetTaskInterface()->AddTask([handle = RE::ActorHandle(a_actor)] { EnforceAndWatch(handle); });
	}

	// Reads the settings and applies them to everyone nearby.
	void QueueRefresh()
	{
		F4SE::GetTaskInterface()->AddTask([] {
			settings.Load();
			if (const auto player = RE::PlayerCharacter::GetSingleton()) {
				EnforceAndWatch(RE::ActorHandle(player));
			}
			if (const auto lists = RE::ProcessLists::GetSingleton()) {
				const auto handles = lists->highActorHandles;
				for (const auto& handle : handles) {
					EnforceAndWatch(handle);
				}
			}
		});
	}

	template <class F>
	bool HookCall(REL::ID a_function, std::ptrdiff_t a_offset, F* a_hook, F*& a_original)
	{
		const auto call = a_function.address() + a_offset;
		if (*reinterpret_cast<const std::uint8_t*>(call) != 0xE8) {
			REX::ERROR("no call at {:X}", call);
			return false;
		}
		a_original = reinterpret_cast<F*>(REL::GetTrampoline().write_call<5>(call, a_hook));
		return true;
	}

	// The game asks CanEquip before the player equips from the Pip-Boy, a favorite or a container,
	// or has a companion equip something in the trade menu, and shows the matching message when the
	// answer is no. It only applies its own power armor rule to armor, so this gives the same answer
	// for restricted weapons.
	struct CanEquip
	{
		using Result = RE::ActorEquipManager::CanEquipResult;

		static Result Hook(RE::ActorEquipManager* a_manager, RE::Actor* a_actor, const std::uint32_t& a_handleID, std::uint32_t a_stackID)
		{
			const auto result = original(a_manager, a_actor, a_handleID, a_stackID);
			if (result != Result::kSuccess || !a_actor || !IsBarred(*a_actor)) {
				return result;
			}

			const auto inventory = RE::BGSInventoryInterface::GetSingleton();
			const auto item = inventory ? inventory->RequestInventoryItem(a_handleID) : nullptr;
			if (!item || !IsRestricted(item->object)) {
				return result;
			}

			// The same question is asked before taking an item off, which is always allowed.
			const auto stack = item->GetStackByID(a_stackID);
			return stack && stack->IsEquipped() ? result : Result::kPAWhileNotInPA;
		}

		static inline Result (*original)(RE::ActorEquipManager*, RE::Actor*, const std::uint32_t&, std::uint32_t){ nullptr };
	};

	// Combat AI asks this about every weapon it carries each time it picks one, so answering no makes
	// it choose another, and entering or leaving power armor needs no extra work.
	struct CanUseInCombat
	{
		static bool Hook(void* a_inventory, void* a_item)
		{
			return original(a_inventory, a_item) && !IsBlocked(a_inventory, a_item);
		}

		static inline bool (*original)(void*, void*){ nullptr };

	private:
		// CommonLibF4 doesn't describe these types. Offsets are from the 1.10.163 disassembly.
		template <class T>
		static const T& At(const void* a_base, std::size_t a_offset)
		{
			return *reinterpret_cast<const T*>(static_cast<const std::byte*>(a_base) + a_offset);
		}

		static bool IsBlocked(const void* a_inventory, const void* a_item)
		{
			if (!IsRestricted(At<const RE::TESForm*>(a_item, 0x10))) {
				return false;
			}

			// The controller caches its actor at times and otherwise has only the handle.
			const auto controller = At<const void*>(a_inventory, 0x0);
			if (const auto cached = At<const RE::Actor*>(controller, 0x178)) {
				return IsBarred(*cached);
			}
			const auto actor = At<RE::ActorHandle>(controller, 0x68).get();
			return actor && IsBarred(*actor);
		}
	};

	// Catches what never asks CanEquip: scripts and automatic equips, such as an NPC spawning.
	class EquipSink : public RE::BSTEventSink<RE::TESEquipEvent>
	{
		RE::BSEventNotifyControl ProcessEvent(const RE::TESEquipEvent& a_event, RE::BSTEventSource<RE::TESEquipEvent>*) override
		{
			if (a_event.equipped && a_event.actor && IsRestricted(RE::TESForm::GetFormByID(a_event.baseObject))) {
				if (const auto actor = a_event.actor->As<RE::Actor>()) {
					QueueEnforce(actor);
				}
			}
			return RE::BSEventNotifyControl::kContinue;
		}
	};

	// Runs every frame while the game isn't paused, and rechecks the watched actors twice a second.
	struct PlayerUpdate
	{
		static void Hook(RE::PlayerCharacter* a_player, float a_delta)
		{
			original(a_player, a_delta);

			using Clock = std::chrono::steady_clock;
			static Clock::time_point next;
			if (const auto now = Clock::now(); isWatching && now >= next) {
				next = now + std::chrono::milliseconds(500);
				F4SE::GetTaskInterface()->AddTask(CheckWatched);
			}
		}

		static void Install()
		{
			REL::Relocation<std::uintptr_t> vtable{ RE::VTABLE::PlayerCharacter[0] };
			original = reinterpret_cast<decltype(original)>(vtable.write_vfunc(0xCF, Hook));
		}

		static inline void (*original)(RE::PlayerCharacter*, float){ nullptr };
	};

	// MCM opens from the pause menu and saves each change right away.
	class MenuSink : public RE::BSTEventSink<RE::MenuOpenCloseEvent>
	{
		RE::BSEventNotifyControl ProcessEvent(const RE::MenuOpenCloseEvent& a_event, RE::BSTEventSource<RE::MenuOpenCloseEvent>*) override
		{
			if (!a_event.opening && a_event.menuName == std::string_view{ "PauseMenu" }) {
				QueueRefresh();
			}
			return RE::BSEventNotifyControl::kContinue;
		}
	};

	void Start()
	{
		const auto data = RE::TESDataHandler::GetSingleton();
		restricted = data ? data->LookupForm<RE::BGSListForm>(WEAPONS_ID, PLUGIN_FILE) : nullptr;
		races = data ? data->LookupForm<RE::BGSListForm>(RACES_ID, PLUGIN_FILE) : nullptr;
		if (!restricted || !races) {
			REX::ERROR("{} is missing or incomplete, so no weapon is restricted", PLUGIN_FILE);
			return;
		}

		settings.Load();

		static EquipSink equipSink;
		static MenuSink  menuSink;
		RE::TESEquipEvent::GetEventSource()->RegisterSink(&equipSink);
		if (const auto ui = RE::UI::GetSingleton()) {
			ui->RegisterSink(&menuSink);
		}
		REX::INFO("{} weapons need power armor, for {} NPC races", restricted->arrayOfForms.size(), races->arrayOfForms.size());
	}

	void OnMessage(F4SE::MessagingInterface::Message* a_message)
	{
		if (a_message->type == F4SE::MessagingInterface::kGameDataReady && a_message->data && !restricted) {
			Start();
		} else if (a_message->type == F4SE::MessagingInterface::kPostLoadGame) {
			QueueRefresh();
		}
	}
}

// F4SE 0.6.23 loads a plugin only if it exports F4SEPlugin_Query as well as F4SEPlugin_Load.
F4SE_PLUGIN_QUERY(const F4SE::QueryInterface* a_f4se, F4SE::PluginInfo* a_info)
{
	a_info->infoVersion = F4SE::PluginInfo::kVersion;
	a_info->name = "PowerArmorWeapons";
	a_info->version = 1;
	return !a_f4se->IsEditor() && a_f4se->RuntimeVersion() == F4SE::RUNTIME_1_10_163;
}

F4SE_PLUGIN_LOAD(const F4SE::LoadInterface* a_f4se)
{
	if (a_f4se->IsEditor() || a_f4se->RuntimeVersion() != F4SE::RUNTIME_1_10_163) {
		return false;
	}
	Startup::Init(a_f4se, { .trampoline = true, .trampolineSize = 128 });

	// All callers in 1.10.163, checked against its disassembly. CanEquip: the equip toggle and the
	// container menu's equip button. The other five: every place combat AI compares its weapons.
	const bool hooked =
		HookCall(REL::ID(332489), 0x17A, CanEquip::Hook, CanEquip::original) &&
		HookCall(REL::ID(767612), 0x1A1, CanEquip::Hook, CanEquip::original) &&
		HookCall(REL::ID(770917), 0x1D, CanUseInCombat::Hook, CanUseInCombat::original) &&
		HookCall(REL::ID(411308), 0x1D, CanUseInCombat::Hook, CanUseInCombat::original) &&
		HookCall(REL::ID(104233), 0x91, CanUseInCombat::Hook, CanUseInCombat::original) &&
		HookCall(REL::ID(43190), 0x3F, CanUseInCombat::Hook, CanUseInCombat::original) &&
		HookCall(REL::ID(827639), 0x3F, CanUseInCombat::Hook, CanUseInCombat::original);
	if (hooked) {
		REX::INFO("equip and combat hooks are in");
	} else {
		REX::ERROR("this Fallout4.exe is not laid out as expected, so some checks are missing");
	}
	PlayerUpdate::Install();
	F4SE::GetMessagingInterface()->RegisterListener(OnMessage);

	// Returning false would unload the DLL while the game still calls its hooks.
	return true;
}
