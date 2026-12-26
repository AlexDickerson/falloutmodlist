#include "SmallGuns.h"

#include <GameThread.h>
#include <Startup.h>

namespace
{
	constexpr std::string_view PLUGIN_FILE{ "PowerArmorWeapons.esp" };
	constexpr RE::TESFormID    WEAPONS_ID{ 0x800 };
	constexpr RE::TESFormID    RACES_ID{ 0x801 };

	const RE::BGSListForm* restricted{ nullptr };
	const RE::BGSListForm* races{ nullptr };

	// Guns made for human hands. Filled once at the start, then only read.
	std::unordered_map<RE::TESFormID, SmallGuns::Size> smallGuns;

	// Who a rule applies to. Read on the main thread, used by combat threads too.
	struct Rule
	{
		std::atomic_bool player{ true };
		std::atomic_bool companions{ true };
		std::atomic_bool npcs{ true };

		// MCM's own layout: shipped defaults, then what the player changed. Works without MCM.
		void Load(const char* a_section)
		{
			const auto read = [a_section](const char* a_key) {
				const auto value = REX::W32::GetPrivateProfileIntA(a_section, a_key, 1, ".\\Data\\MCM\\Config\\PowerArmorWeapons\\settings.ini");
				return REX::W32::GetPrivateProfileIntA(a_section, a_key, static_cast<std::int32_t>(value), ".\\Data\\MCM\\Settings\\PowerArmorWeapons.ini") != 0;
			};
			player = read("bPlayer");
			companions = read("bCompanions");
			npcs = read("bNPCs");
			REX::INFO("{}: player {}, companions {}, other NPCs {}", a_section, player.load(), companions.load(), npcs.load());
		}

		bool AppliesTo(const RE::Actor& a_actor) const
		{
			if (&a_actor == RE::PlayerCharacter::GetSingleton()) {
				return player;
			}

			// The flag Papyrus IsPlayerTeammate reads.
			const bool teammate = (a_actor.niFlags.flags & (1u << 26)) != 0;
			if (!(teammate ? companions : npcs)) {
				return false;
			}

			// Only listed races, so super mutants, robots and creatures keep their weapons.
			const auto race = a_actor.GetRace();
			return race && races && races->ContainsItem(race);
		}
	};

	Rule heavyRule;  // heavy weapons need power armor
	Rule smallRule;  // small guns can't be used in it

	// How much of the player's Sneak skill counts in power armor.
	std::atomic<float> sneakInArmor{ 0.5f };

	void LoadSettings()
	{
		heavyRule.Load("Restrict");
		smallRule.Load("SmallGuns");

		const auto shipped = REX::W32::GetPrivateProfileIntA("Sneaking", "iPercent", 50, ".\\Data\\MCM\\Config\\PowerArmorWeapons\\settings.ini");
		const auto percent = REX::W32::GetPrivateProfileIntA("Sneaking", "iPercent", static_cast<std::int32_t>(shipped), ".\\Data\\MCM\\Settings\\PowerArmorWeapons.ini");
		sneakInArmor = static_cast<float>(std::clamp<std::int64_t>(percent, 0, 100)) / 100.0f;
		REX::INFO("sneaking in power armor: {:g} of the skill", sneakInArmor.load());
	}

	bool IsRestricted(const RE::TESForm* a_form)
	{
		return restricted && a_form && restricted->ContainsItem(a_form);
	}

	SmallGuns::Size GetSize(const RE::TESForm* a_form)
	{
		const auto found = a_form ? smallGuns.find(a_form->GetFormID()) : smallGuns.end();
		return found != smallGuns.end() ? found->second : SmallGuns::Size::kBig;
	}

	bool IsListed(const RE::TESForm* a_form)
	{
		return IsRestricted(a_form) || GetSize(a_form) != SmallGuns::Size::kBig;
	}

	// The game's laser, plasma and Institute guns are pistols or rifles, depending on their grip.
	bool HasStock(const RE::TESForm& a_gun, const RE::TBO_InstanceData* a_instance)
	{
		constexpr RE::TESFormID RIFLE{ 0x0004A0A1 };

		const auto weapon = a_gun.As<RE::TESObjectWEAP>();
		const auto data = static_cast<const RE::TESObjectWEAP::InstanceData*>(a_instance);
		return weapon && (data && data->keywords ? data->keywords->HasKeywordID(RIFLE) : weapon->HasKeywordID(RIFLE));
	}

	// Whether an NPC carries a gun that is big enough for power armor, and ammo for it.
	bool HasBigGun(const RE::Actor& a_actor)
	{
		const auto inventory = a_actor.inventoryList;
		if (!inventory) {
			return false;
		}
		const RE::BSAutoReadLock lock{ inventory->rwLock };
		const auto                carries = [&](const RE::TESForm* a_form) {
			return std::ranges::any_of(inventory->data, [&](const auto& a_item) { return a_item.object == a_form; });
		};
		return std::ranges::any_of(inventory->data, [&](const auto& a_item) {
			const auto weapon = a_item.object ? a_item.object->template As<RE::TESObjectWEAP>() : nullptr;
			if (!weapon || !weapon->IsGunWeapon() || GetSize(weapon) != SmallGuns::Size::kBig) {
				return false;
			}
			// Attachments can change the ammo, so the gun's own data comes first.
			const auto instance = static_cast<const RE::TESObjectWEAP::InstanceData*>(a_item.GetInstanceData(0));
			const auto ammo = instance ? instance->ammo : weapon->weaponData.ammo;
			return !ammo || carries(ammo);
		});
	}

	enum class Verdict
	{
		kAllowed,
		kNeedsPowerArmor,
		kTooSmall
	};

	// Whether a rule stops this actor from using this weapon right now.
	Verdict Judge(const RE::Actor& a_actor, const RE::TESForm* a_weapon, const RE::TBO_InstanceData* a_instance)
	{
		if (IsRestricted(a_weapon)) {
			return heavyRule.AppliesTo(a_actor) && !RE::PowerArmor::ActorInPowerArmor(a_actor) ? Verdict::kNeedsPowerArmor : Verdict::kAllowed;
		}

		const auto size = GetSize(a_weapon);
		if (size == SmallGuns::Size::kBig || !smallRule.AppliesTo(a_actor) || !RE::PowerArmor::ActorInPowerArmor(a_actor)) {
			return Verdict::kAllowed;
		}
		if (&a_actor == RE::PlayerCharacter::GetSingleton()) {
			return size == SmallGuns::Size::kSmallPistol && HasStock(*a_weapon, a_instance) ? Verdict::kAllowed : Verdict::kTooSmall;
		}
		// An NPC with nothing bigger to shoot keeps its gun, because it would fight with its fists otherwise. Energy pistols
		// are left alone, because combat AI doesn't say which grip the gun has.
		return size == SmallGuns::Size::kSmall && HasBigGun(a_actor) ? Verdict::kTooSmall : Verdict::kAllowed;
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

	// Actors holding a listed weapon. The game announces an equip, but not entering or leaving power
	// armor, so they are checked again until they put it away.
	std::vector<RE::ActorHandle> watched;  // main thread only
	std::atomic_bool             isWatching{ false };

	// Takes a listed weapon out of the actor's hands if they may not use it.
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
				if (IsListed(equipped.item.object)) {
					found.push_back(equipped);
				}
			}
		}

		if (found.empty()) {
			return false;
		}

		auto verdict = Verdict::kAllowed;
		std::erase_if(found, [&](const auto& a_equipped) {
			const auto one = Judge(a_actor, a_equipped.item.object, a_equipped.item.instanceData.get());
			if (one != Verdict::kAllowed) {
				verdict = one;
			}
			return one == Verdict::kAllowed;
		});
		if (found.empty() || RecentlyEnforced(a_actor)) {
			return true;
		}

		const bool small = verdict == Verdict::kTooSmall;
		for (const auto& equipped : found) {
			// The arguments Papyrus UnequipItem uses. Queued, so it is safe on any thread.
			manager->UnequipObject(&a_actor, &equipped.item, 1, equipped.equipSlot, static_cast<std::uint32_t>(-1), true, false, true, false, nullptr);
			REX::INFO("unequipped {:08X} from {:08X}: {}", equipped.item.object->GetFormID(), a_actor.GetFormID(), small ? "too small for power armor" : "not in power armor");
		}

		if (&a_actor == RE::PlayerCharacter::GetSingleton()) {
			RE::SendHUDMessage::ShowHUDMessage(small ? "Your gun is too small for power armor and has been unequipped." : "Heavy weapon has been unequipped.", nullptr, true, true);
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
		GameThread::AddTask("after equipping", [handle = RE::ActorHandle(a_actor)] { EnforceAndWatch(handle); });
	}

	// Reads the settings and applies them to everyone nearby.
	void QueueRefresh()
	{
		GameThread::AddTask("refresh", [] {
			LoadSettings();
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
	// answer is no. It only applies its own power armor rules to armor, so this gives the same answers
	// for listed weapons.
	// Site makes a copy for each place that is hooked: each has to remember what was called there before. Another plugin may
	// have hooked one of the places and not the other, and one shared pointer then drops that plugin's hook.
	template <int Site>
	struct CanEquip
	{
		using Result = RE::ActorEquipManager::CanEquipResult;

		static Result Hook(RE::ActorEquipManager* a_manager, RE::Actor* a_actor, const std::uint32_t& a_handleID, std::uint32_t a_stackID)
		{
			const auto result = original(a_manager, a_actor, a_handleID, a_stackID);
			if (result != Result::kSuccess || !a_actor) {
				return result;
			}

			const auto inventory = RE::BGSInventoryInterface::GetSingleton();
			const auto item = inventory ? inventory->RequestInventoryItem(a_handleID) : nullptr;
			if (!item || !IsListed(item->object)) {
				return result;
			}

			// The same question is asked before taking an item off, which is always allowed.
			const auto stack = item->GetStackByID(a_stackID);
			if (stack && stack->IsEquipped()) {
				return result;
			}
			switch (Judge(*a_actor, item->object, stack ? item->GetInstanceData(a_stackID) : nullptr)) {
			case Verdict::kNeedsPowerArmor:
				return Result::kPAWhileNotInPA;
			case Verdict::kTooSmall:
				return Result::kNonPAWhileInPA;
			default:
				return result;
			}
		}

		static inline Result (*original)(RE::ActorEquipManager*, RE::Actor*, const std::uint32_t&, std::uint32_t){ nullptr };
	};

	// Combat AI asks this about every weapon it carries each time it picks one, so answering no makes
	// it choose another, and entering or leaving power armor needs no extra work.
	template <int Site>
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
			const auto weapon = At<const RE::TESForm*>(a_item, 0x10);
			if (!IsListed(weapon)) {
				return false;
			}

			// The controller caches its actor at times and otherwise has only the handle.
			const auto controller = At<const void*>(a_inventory, 0x0);
			if (const auto cached = At<const RE::Actor*>(controller, 0x178)) {
				return Judge(*cached, weapon, nullptr) != Verdict::kAllowed;
			}
			const auto actor = At<RE::ActorHandle>(controller, 0x68).get();
			return actor && Judge(*actor, weapon, nullptr) != Verdict::kAllowed;
		}
	};

	// Catches what never asks CanEquip: scripts and automatic equips, such as an NPC spawning.
	class EquipSink : public RE::BSTEventSink<RE::TESEquipEvent>
	{
		RE::BSEventNotifyControl ProcessEvent(const RE::TESEquipEvent& a_event, RE::BSTEventSource<RE::TESEquipEvent>*) override
		{
			if (a_event.equipped && a_event.actor && IsListed(RE::TESForm::GetFormByID(a_event.baseObject))) {
				if (const auto actor = a_event.actor->As<RE::Actor>()) {
					QueueEnforce(actor);
				}
			}
			return RE::BSEventNotifyControl::kContinue;
		}
	};

	// Power armor is loud. Each time somebody looks for the player, the game puts together the player's Sneak skill and lets
	// perks change it. This comes right after the perks.
	struct SneakSkill
	{
		// Can run on several threads at once.
		static void Hook(RE::BGSEntryPoint::ENTRY_POINT a_entry, RE::Actor* a_sneaker, void* a_observer, float* a_skill)
		{
			original(a_entry, a_sneaker, a_observer, a_skill);
			if (a_sneaker && a_sneaker == RE::PlayerCharacter::GetSingleton()) {
				*a_skill *= scale;
			}
		}

		// Main thread. Works out what the player wears.
		static void Refresh(const RE::PlayerCharacter& a_player)
		{
			const bool  clumsy = RE::PowerArmor::ActorInPowerArmor(a_player) && !HasStealthBoy(a_player);
			const float now = clumsy ? sneakInArmor.load() : 1.0f;
			if (scale.exchange(now) != now) {
				REX::INFO("the player's Sneak skill counts x{:g}", now);
			}
		}

		// The upgrade for the torso brings this keyword along.
		static bool HasStealthBoy(const RE::PlayerCharacter& a_player)
		{
			constexpr RE::TESFormID STEALTH_BOY{ 0x238430 };  // dn_HasMisc_StealthBoy in Fallout4.esm

			const auto inventory = a_player.inventoryList;
			if (!inventory) {
				return false;
			}
			const RE::BSAutoReadLock lock{ inventory->rwLock };
			return std::ranges::any_of(inventory->data, [](const auto& a_item) {
				if (!a_item.object || !a_item.object->Is(RE::ENUM_FORM_ID::kARMO)) {
					return false;
				}
				std::uint32_t id = 0;
				for (auto stack = a_item.stackData.get(); stack; stack = stack->nextStack.get(), ++id) {
					if (!stack->IsEquipped()) {
						continue;
					}
					const auto instance = static_cast<const RE::TESObjectARMO::InstanceData*>(a_item.GetInstanceData(id));
					if (instance && instance->keywords && instance->keywords->HasKeywordID(STEALTH_BOY)) {
						return true;
					}
				}
				return false;
			});
		}

		static inline std::atomic<float> scale{ 1.0f };
		static inline void (*original)(RE::BGSEntryPoint::ENTRY_POINT, RE::Actor*, void*, float*){ nullptr };
	};

	// Runs every frame while the game isn't paused, and rechecks the watched actors twice a second.
	struct PlayerUpdate
	{
		static void Hook(RE::PlayerCharacter* a_player, float a_delta)
		{
			original(a_player, a_delta);
			GameThread::Check("player update");

			using Clock = std::chrono::steady_clock;
			static Clock::time_point next;
			if (const auto now = Clock::now(); now >= next) {
				next = now + std::chrono::milliseconds(500);
				SneakSkill::Refresh(*a_player);
				if (isWatching) {
					GameThread::AddTask("watched actors", CheckWatched);
				}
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

	void LoadSmallGuns(RE::TESDataHandler& a_data)
	{
		std::ifstream file{ SmallGuns::FILE_PATH };
		std::ifstream families{ GunFamilies::FILE_PATH };
		if (!file || !families) {
			REX::ERROR("{} is missing, so small guns can be used in power armor", file ? GunFamilies::FILE_PATH : SmallGuns::FILE_PATH);
			return;
		}

		std::size_t broken = 0;
		const auto  lists = SmallGuns::Read(file, broken);
		const auto  add = [&](const GunFamilies::Entry& a_gun, SmallGuns::Size a_size) {
			// Guns of mods that aren't installed are skipped.
			if (const auto weapon = a_data.LookupForm<RE::TESObjectWEAP>(a_gun.formID, a_gun.plugin)) {
				smallGuns.insert_or_assign(weapon->GetFormID(), a_size);
			}
		};
		for (const auto& gun : GunFamilies::Read(families)) {
			if (lists.IsSmallFamily(gun.family)) {
				add(gun, SmallGuns::Size::kSmall);
			}
		}
		for (const auto& gun : lists.guns) {
			add(gun, SmallGuns::ToSize(gun.family));
		}
		std::erase_if(smallGuns, [](const auto& a_gun) { return a_gun.second == SmallGuns::Size::kBig; });
		if (broken) {
			REX::WARN("{} lines of {} can't be read", broken, SmallGuns::FILE_PATH);
		}
		REX::INFO("{} guns are too small for power armor", smallGuns.size());
	}

	void Start()
	{
		const auto data = RE::TESDataHandler::GetSingleton();
		restricted = data ? data->LookupForm<RE::BGSListForm>(WEAPONS_ID, PLUGIN_FILE) : nullptr;
		races = data ? data->LookupForm<RE::BGSListForm>(RACES_ID, PLUGIN_FILE) : nullptr;
		if (!restricted || !races) {
			REX::ERROR("{} is missing or incomplete, so no weapon is restricted", PLUGIN_FILE);
			return;
		}

		LoadSmallGuns(*data);
		LoadSettings();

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
	Startup::Init(a_f4se, { .trampoline = true, .trampolineSize = 192 });

	// All callers in 1.10.163, checked against its disassembly. CanEquip: the equip toggle and the
	// container menu's equip button. The other five: every place combat AI compares its weapons.
	const bool hooked =
		HookCall(REL::ID(332489), 0x17A, CanEquip<0>::Hook, CanEquip<0>::original) &&
		HookCall(REL::ID(767612), 0x1A1, CanEquip<1>::Hook, CanEquip<1>::original) &&
		HookCall(REL::ID(770917), 0x1D, CanUseInCombat<0>::Hook, CanUseInCombat<0>::original) &&
		HookCall(REL::ID(411308), 0x1D, CanUseInCombat<1>::Hook, CanUseInCombat<1>::original) &&
		HookCall(REL::ID(104233), 0x91, CanUseInCombat<2>::Hook, CanUseInCombat<2>::original) &&
		HookCall(REL::ID(43190), 0x3F, CanUseInCombat<3>::Hook, CanUseInCombat<3>::original) &&
		HookCall(REL::ID(827639), 0x3F, CanUseInCombat<4>::Hook, CanUseInCombat<4>::original);
	if (hooked) {
		REX::INFO("equip and combat hooks are in");
	} else {
		REX::ERROR("this Fallout4.exe is not laid out as expected, so some checks are missing");
	}
	// Where detection gathers what it knows about the one it looks for.
	if (!HookCall(REL::ID(421115), 0x6B2, SneakSkill::Hook, SneakSkill::original)) {
		REX::ERROR("power armor doesn't make sneaking harder");
	}
	PlayerUpdate::Install();
	F4SE::GetMessagingInterface()->RegisterListener(OnMessage);

	// Returning false would unload the DLL while the game still calls its hooks.
	return true;
}
