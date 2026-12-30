#include "SavedChoices.h"
#include "Cycle.h"
#include "Shells.h"

#include <AmmoSwitchAPI.h>
#include <GameThread.h>
#include <NextMagazineAPI.h>
#include <Startup.h>

#include <fstream>

namespace
{
	constexpr std::string_view PLUGIN_FILE{ "AmmoSwitch.esp" };
	constexpr RE::TESFormID    GROUPS_ID{ 0x800 };
	constexpr const char*      INI_FILE{ ".\\Data\\F4SE\\Plugins\\AmmoSwitch.ini" };

	using Group = std::vector<RE::TESAmmo*>;
	std::vector<Group> groups;  // filled once, before any save loads
	std::int32_t       switchKey{ 0 };

	constexpr const char*                      SHELLS_FILE{ "Data\\F4SE\\Plugins\\AmmoSwitch_Shells.txt" };
	std::unordered_map<const RE::TESAmmo*, int> pellets;  // how many a shell holds; filled with the groups

	NextMagazine::Choose chooseNext{ nullptr };  // null without a current Magazines.dll

	// True while a save loads. The engine restores the loaded ammo itself, and the choices in memory
	// may still belong to the previous game.
	std::atomic_bool loading{ false };

	// The last ammo picked for each type of gun, by form ID. A gun on its own ammo has no entry.
	class Choices
	{
	public:
		void Set(RE::TESFormID a_weapon, RE::TESFormID a_ammo)
		{
			const std::scoped_lock lock{ mutex };
			ammoByWeapon[a_weapon] = a_ammo;
		}

		void Remove(RE::TESFormID a_weapon)
		{
			const std::scoped_lock lock{ mutex };
			ammoByWeapon.erase(a_weapon);
		}

		void Clear()
		{
			const std::scoped_lock lock{ mutex };
			ammoByWeapon.clear();
		}

		RE::TESAmmo* Get(RE::TESFormID a_weapon) const
		{
			const std::scoped_lock lock{ mutex };
			const auto             it = ammoByWeapon.find(a_weapon);
			return it != ammoByWeapon.end() ? RE::TESForm::GetFormByID<RE::TESAmmo>(it->second) : nullptr;
		}

		void Save(const F4SE::SerializationInterface* a_save) const
		{
			const std::scoped_lock lock{ mutex };
			if (ammoByWeapon.size() > SavedChoices::LIMIT || !a_save->OpenRecord(RECORD, VERSION) || !a_save->WriteRecordData(static_cast<std::uint32_t>(ammoByWeapon.size()))) {
				REX::ERROR("could not save the ammo choices");
				return;
			}
			for (const auto& [weapon, ammo] : ammoByWeapon) {
				if (!a_save->WriteRecordData(weapon) || !a_save->WriteRecordData(ammo)) {
					REX::ERROR("could not save the ammo choices");
					return;
				}
			}
		}

		void Load(const F4SE::SerializationInterface* a_save)
		{
			const std::scoped_lock lock{ mutex };
			ammoByWeapon.clear();

			std::uint32_t type = 0, version = 0, length = 0;
			while (a_save->GetNextRecordInfo(type, version, length)) {
				if (type != RECORD || version != VERSION) {
					continue;
				}
				if (!SavedChoices::Read(*a_save, length, ammoByWeapon)) {
					REX::ERROR("discarded incomplete or invalid ammo choices");
				}
			}
		}

	private:
		static constexpr std::uint32_t RECORD{ 'CHCE' };
		static constexpr std::uint32_t VERSION{ 1 };

		mutable std::mutex                               mutex;
		std::unordered_map<RE::TESFormID, RE::TESFormID> ammoByWeapon;
	};
	Choices choices;

	// The ammo the gun is chambered for, which its receiver can change.
	RE::TESAmmo* StandardAmmo(const RE::BGSObjectInstance& a_gun)
	{
		if (const auto data = static_cast<const RE::TESObjectWEAP::InstanceData*>(a_gun.instanceData.get())) {
			return data->ammo;
		}
		return static_cast<const RE::TESObjectWEAP*>(a_gun.object)->weaponData.ammo;
	}

	const Group* FindGroup(const RE::TESAmmo* a_ammo)
	{
		const auto it = std::ranges::find_if(groups, [&](const Group& a_group) { return a_ammo && std::ranges::contains(a_group, a_ammo); });
		return it != groups.end() ? &*it : nullptr;
	}

	// The game takes the number of pellets, and an attachment's projectile, from the gun and not from the shell. So the
	// player's gun gets those of a listed shell while it isn't the gun's own, and its own back afterwards. This is the data of
	// one gun, which the game builds from its attachments, never the record.
	class Shell
	{
	public:
		void Apply(const RE::BGSObjectInstance& a_gun, RE::TESAmmo* a_ammo)
		{
			if (!a_ammo) {
				return;
			}
			const auto data = static_cast<RE::TESObjectWEAP::InstanceData*>(a_gun.instanceData.get());
			const auto ranged = data ? data->rangedData : nullptr;
			const auto shell = pellets.find(a_ammo);
			if (!ranged || (shell == pellets.end() && !pellets.contains(data->ammo))) {
				return;
			}
			if (ranged == static_cast<const RE::TESObjectWEAP*>(a_gun.object)->weaponData.rangedData) {
				REX::WARN("gun {:08X} shares its data with its record, so its pellets stay as they are", a_gun.object->GetFormID());
				return;
			}
			const std::scoped_lock lock{ mutex };
			auto                   own = std::ranges::find_if(changed, [&](const Own& a_own) { return a_own.data.get() == a_gun.instanceData.get(); });
			if (a_ammo == data->ammo || shell == pellets.end()) {
				if (own != changed.end()) {
					ranged->numProjectiles = own->pellets;
					ranged->overrideProjectile = own->projectile;
					changed.erase(own);
					REX::INFO("the gun has its own {} pellets again", ranged->numProjectiles);
				}
				return;
			}
			const auto count = static_cast<std::int8_t>(shell->second);
			if (own != changed.end() && ranged->numProjectiles == count && ranged->overrideProjectile == a_ammo->data.projectile) {
				return;
			}
			if (own == changed.end()) {
				changed.push_back({ a_gun.instanceData, ranged->numProjectiles, ranged->overrideProjectile });
			}
			ranged->numProjectiles = count;
			ranged->overrideProjectile = a_ammo->data.projectile;
			REX::INFO("ammo {:08X} makes it {} pellets", a_ammo->GetFormID(), shell->second);
		}

		// Another game's guns.
		void Clear()
		{
			const std::scoped_lock lock{ mutex };
			changed.clear();
		}

	private:
		struct Own
		{
			RE::BSTSmartPointer<RE::TBO_InstanceData> data;  // kept alive, so that no other gun gets its address
			std::int8_t                               pellets;
			RE::BGSProjectile*                        projectile;
		};

		std::mutex       mutex;
		std::vector<Own> changed;
	};
	Shell shells;

	// Loads the remembered ammo in place of the gun's own, if it still fits and the player has some.
	void ApplyChoice(RE::Actor& a_player, const RE::EquippedItem& a_gun)
	{
		const auto choice = choices.Get(a_gun.item.object->GetFormID());
		if (!choice || choice == a_player.GetCurrentAmmo(a_gun.equipIndex)) {
			return;
		}
		const auto group = FindGroup(StandardAmmo(a_gun.item));
		const auto carried = a_player.GetInventoryObjectCount(choice);
		if (!group || !std::ranges::contains(*group, choice) || carried == 0) {
			return;
		}
		const auto loaded = a_player.GetCurrentAmmoCount(a_gun.equipIndex);
		a_player.SetCurrentAmmo(a_gun.equipIndex, choice);
		a_player.SetCurrentAmmoCount(a_gun.equipIndex, std::min(loaded, carried));
	}

	// Thrown weapons sit in another equip index.
	const RE::BGSEquipIndex& GunIndex()
	{
		static const REL::Relocation<const RE::BGSEquipIndex*> index{ REL::ID(1148511) };
		return *index;
	}

	// The gun in the player's hands.
	std::optional<RE::EquippedItem> EquippedGun(const RE::Actor& a_player)
	{
		const auto process = a_player.currentProcess;
		if (!process || !process->middleHigh) {
			return std::nullopt;
		}
		const RE::BSAutoLock lock{ process->middleHigh->equippedItemsLock };
		for (const auto& equipped : process->middleHigh->equippedItems) {
			if (equipped.equipIndex.index == GunIndex().index && equipped.item.object && equipped.item.object->IsWeapon()) {
				return equipped;
			}
		}
		return std::nullopt;
	}

	// The player's gun's own ammo, if a_loaded is a listed alternative to it. Null otherwise.
	RE::TESAmmo* ReplacedAmmo(const RE::Actor& a_player, const RE::TESAmmo* a_loaded)
	{
		const auto gun = a_loaded ? EquippedGun(a_player) : std::nullopt;
		const auto standard = gun ? StandardAmmo(gun->item) : nullptr;
		if (!standard || standard == a_loaded) {
			return nullptr;
		}
		const auto group = FindGroup(standard);
		return group && std::ranges::contains(*group, a_loaded) ? standard : nullptr;
	}

	bool CanSwitchNow(const RE::Actor& a_player)
	{
		const auto ui = RE::UI::GetSingleton();
		if (loading || !ui || ui->GameIsPaused() || ui->GetMenuOpen("VATSMenu") || !a_player.GetWeaponMagicDrawn()) {
			return false;
		}
		// The game holds the gun at the ready for about five seconds after some shots. That is state 5, which
		// CommonLibF4 calls kThrowing by mistake: ReadyStateChangeHandler sets it. So it doesn't count here.
		switch (a_player.gunState) {
		case RE::GUN_STATE::kReloading:
		case RE::GUN_STATE::kFire:
		case RE::GUN_STATE::kFireSighted:
			return false;
		default:
			return true;
		}
	}

	// Changes the ammo of the gun in hand and starts the reload. False, with nothing changed, if that isn't possible now.
	bool Load(RE::TESAmmo* a_next)
	{
		const auto player = RE::PlayerCharacter::GetSingleton();
		if (!player || !a_next || !CanSwitchNow(*player)) {
			return false;
		}
		const auto gun = EquippedGun(*player);
		const auto standard = gun ? StandardAmmo(gun->item) : nullptr;
		const auto group = FindGroup(standard);
		if (!group || !std::ranges::contains(*group, a_next) || player->GetInventoryObjectCount(a_next) == 0) {
			return false;
		}

		const auto before = player->GetCurrentAmmo(gun->equipIndex);
		const auto weapon = gun->item.object->GetFormID();
		const auto loaded = player->GetCurrentAmmoCount(gun->equipIndex);
		const auto gunState = static_cast<std::uint32_t>(player->gunState);

		// Loaded rounds stay in the inventory until they are fired, so emptying the magazine loses nothing.
		player->SetCurrentAmmo(gun->equipIndex, a_next);
		player->SetCurrentAmmoCount(gun->equipIndex, 0);

		// The call the game makes when it reloads an empty gun by itself.
		const auto controls = RE::PlayerControls::GetSingleton();
		const bool reloading = controls && controls->DoAction(RE::DEFAULT_OBJECT::kActionReload, RE::ActionInput::ACTIONPRIORITY::kTry);
		if (!reloading) {
			// For example while bashing or throwing. Without a reload, the gun would stay empty until the player reloads it.
			player->SetCurrentAmmo(gun->equipIndex, before);
			player->SetCurrentAmmoCount(gun->equipIndex, loaded);
			REX::INFO("weapon {:08X} keeps its ammo, because the game refused to reload, gun state {}", weapon, gunState);
			return false;
		}
		shells.Apply(gun->item, a_next);

		if (a_next == standard) {
			choices.Remove(weapon);
		} else {
			choices.Set(weapon, a_next->GetFormID());
		}

		const auto message = std::format("{} ({})", RE::TESFullName::GetFullName(*a_next), player->GetInventoryObjectCount(a_next));
		RE::SendHUDMessage::ShowHUDMessage(message.c_str(), nullptr, false, false);
		REX::INFO("weapon {:08X} now uses ammo {:08X}, gun state was {}", weapon, a_next->GetFormID(), gunState);
		return true;
	}

	// The key. With Magazines it only chooses what the next reload loads. Without it, it loads the next type right away.
	void SwitchAmmo()
	{
		const auto player = RE::PlayerCharacter::GetSingleton();
		const auto ui = RE::UI::GetSingleton();
		if (!player || loading || !ui || ui->GameIsPaused() || !player->GetWeaponMagicDrawn()) {
			return;
		}
		if (chooseNext) {
			chooseNext(0);
			return;
		}
		const auto gun = CanSwitchNow(*player) ? EquippedGun(*player) : std::nullopt;
		if (!gun) {
			return;
		}
		const auto group = FindGroup(StandardAmmo(gun->item));
		const auto inStock = [&](RE::TESAmmo* a_ammo) { return player->GetInventoryObjectCount(a_ammo) > 0; };
		const auto next = group ? NextAmmo(*group, player->GetCurrentAmmo(gun->equipIndex), inStock) : nullptr;
		if (!next) {
			RE::SendHUDMessage::ShowHUDMessage("No other ammo type for this gun", nullptr, true, false);
			return;
		}
		Load(next);
	}

	class KeyHandler : public RE::BSInputEventUser
	{
		// Only listens. Answering false leaves the key to everything else that uses it.
		bool ShouldHandleEvent(const RE::InputEvent* a_event) override
		{
			const auto button = a_event ? a_event->As<RE::ButtonEvent>() : nullptr;
			if (button && button->device == RE::INPUT_DEVICE::kKeyboard && button->idCode == switchKey && button->QJustPressed()) {
				GameThread::AddTask("ammo key", SwitchAmmo);
			}
			return false;
		}
	};

	// Equipping a gun, or changing its parts at a workbench, ends with the game loading the gun's own
	// ammo. This puts the remembered ammo back right after, before the magazine is filled.
	struct ResetAmmo
	{
		static void Hook(RE::AIProcess* a_process, RE::Actor* a_actor, const RE::EquippedItem& a_item)
		{
			original(a_process, a_actor, a_item);
			if (!loading && a_actor && a_actor == RE::PlayerCharacter::GetSingleton() && a_item.item.object && a_item.item.object->IsWeapon()) {
				ApplyChoice(*a_actor, a_item);
				shells.Apply(a_item.item, a_actor->GetCurrentAmmo(a_item.equipIndex));
			}
		}

		static inline void (*original)(RE::AIProcess*, RE::Actor*, const RE::EquippedItem&){ nullptr };
	};

	// For checks that insist the loaded ammo is the gun's own. Tells them it is while a listed
	// alternative is loaded. Only for calls whose result is compared and then dropped.
	template <int Site>
	struct LoadedAmmoCheck
	{
		static RE::TESAmmo* Hook(RE::Actor* a_actor, std::uint32_t a_equipIndex)
		{
			const auto loaded = original(a_actor, a_equipIndex);
			if (loaded && a_actor == RE::PlayerCharacter::GetSingleton()) {
				if constexpr (Site == 0) {
					// Before each shot, in case the game went back to the gun's own ammo by itself.
					if (const auto gun = pellets.empty() || a_equipIndex != GunIndex().index ? std::nullopt : EquippedGun(*a_actor)) {
						shells.Apply(gun->item, loaded);
					}
				}
				if (const auto standard = ReplacedAmmo(*a_actor, loaded)) {
					return standard;
				}
			}
			return loaded;
		}

		static inline RE::TESAmmo* (*original)(RE::Actor*, std::uint32_t){ nullptr };
	};
	using TriggerCheck = LoadedAmmoCheck<0>;
	using PickupCheck = LoadedAmmoCheck<1>;

	// A reload is allowed only if the player carries enough of the gun's own ammo. This counts the
	// loaded type instead.
	struct ReloadCheck
	{
		static std::uint32_t Hook(RE::TESObjectREFR* a_owner, const RE::TESBoundObject* a_ammo)
		{
			const auto player = RE::PlayerCharacter::GetSingleton();
			if (player && a_owner == player) {
				const auto loaded = player->GetCurrentAmmo(GunIndex());
				if (loaded && a_ammo && ReplacedAmmo(*player, loaded) == a_ammo) {
					return original(a_owner, loaded);
				}
			}
			return original(a_owner, a_ammo);
		}

		static inline std::uint32_t (*original)(RE::TESObjectREFR*, const RE::TESBoundObject*){ nullptr };
	};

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

	void LoadGroups()
	{
		const auto data = RE::TESDataHandler::GetSingleton();
		const auto lists = data ? data->LookupForm<RE::BGSListForm>(GROUPS_ID, PLUGIN_FILE) : nullptr;
		if (!lists) {
			REX::ERROR("{} is missing, so no gun can switch ammo", PLUGIN_FILE);
			return;
		}
		for (const auto form : lists->arrayOfForms) {
			const auto list = form ? form->As<RE::BGSListForm>() : nullptr;
			if (!list) {
				continue;
			}
			Group group;
			for (const auto entry : list->arrayOfForms) {
				const auto ammo = entry ? entry->As<RE::TESAmmo>() : nullptr;
				// Fusion cores and the like keep their charge in the item, which this doesn't handle.
				if (ammo && ammo->data.health == 0) {
					group.push_back(ammo);
				} else {
					REX::WARN("skipped an entry of list {:08X}: not plain ammo", list->GetFormID());
				}
			}
			groups.push_back(std::move(group));
		}
	}

	void LoadShells()
	{
		const auto    data = RE::TESDataHandler::GetSingleton();
		std::ifstream file{ SHELLS_FILE };
		if (!file || !data) {
			REX::WARN("{} is missing, so shotguns keep to one shell", SHELLS_FILE);
			return;
		}
		for (const auto& entries : Shells::Read(file)) {
			Group group;
			for (const auto& entry : entries) {
				if (const auto ammo = data->LookupForm<RE::TESAmmo>(entry.form, entry.plugin); ammo && ammo->data.projectile && !FindGroup(ammo)) {
					group.push_back(ammo);
					pellets[ammo] = entry.pellets;
				} else {
					REX::WARN("shell {:06X} of {} is not in this game, has no projectile or is in another group", entry.form, entry.plugin);
				}
			}
			if (group.size() > 1) {
				groups.push_back(std::move(group));
			}
		}
	}

	void Start()
	{
		static KeyHandler handler;

		LoadGroups();
		LoadShells();
		chooseNext = NextMagazine::RequestChoose();
		switchKey = static_cast<std::int32_t>(REX::W32::GetPrivateProfileIntA("Controls", "iSwitchKey", 66, INI_FILE));
		if (const auto controls = RE::MenuControls::GetSingleton(); controls && switchKey != 0) {
			controls->RegisterHandler(&handler);
		}
		REX::INFO("{} ammo groups, key {} {}", groups.size(), switchKey, chooseNext ? "chooses the ammo of the next reload" : "switches at once");
	}

	void OnMessage(F4SE::MessagingInterface::Message* a_message)
	{
		switch (a_message->type) {
		case F4SE::MessagingInterface::kGameDataReady:
			if (static bool started = false; a_message->data && !std::exchange(started, true)) {
				Start();
			}
			break;
		case F4SE::MessagingInterface::kPreLoadGame:
			loading = true;
			break;
		case F4SE::MessagingInterface::kPostLoadGame:
			loading = false;
			GameThread::AddTask("after loading", [] {
				const auto player = RE::PlayerCharacter::GetSingleton();
				if (const auto gun = player ? EquippedGun(*player) : std::nullopt) {
					ApplyChoice(*player, *gun);
					shells.Apply(gun->item, player->GetCurrentAmmo(gun->equipIndex));
				}
			});
			break;
		default:
			break;
		}
	}
}

// See include/AmmoSwitchAPI.h.
extern "C" __declspec(dllexport) void AmmoSwitch_Types(std::uint32_t a_ammo, AmmoSwitchAPI::Add a_add, void* a_context)
{
	const auto group = std::ranges::find_if(groups, [&](const Group& a_group) { return std::ranges::contains(a_group, a_ammo, [](const RE::TESAmmo* a_entry) { return a_entry->GetFormID(); }); });
	if (group == groups.end() || !a_add) {
		return;
	}
	for (const auto ammo : *group) {
		a_add(a_context, ammo->GetFormID());
	}
}

extern "C" __declspec(dllexport) bool AmmoSwitch_Load(std::uint32_t a_ammo)
{
	return Load(RE::TESForm::GetFormByID<RE::TESAmmo>(a_ammo));
}

// F4SE 0.6.23 loads a plugin only if it exports F4SEPlugin_Query as well as F4SEPlugin_Load.
F4SE_PLUGIN_QUERY(const F4SE::QueryInterface* a_f4se, F4SE::PluginInfo* a_info)
{
	a_info->infoVersion = F4SE::PluginInfo::kVersion;
	a_info->name = "AmmoSwitch";
	a_info->version = 4;
	return !a_f4se->IsEditor() && a_f4se->RuntimeVersion() == F4SE::RUNTIME_1_10_163;
}

F4SE_PLUGIN_LOAD(const F4SE::LoadInterface* a_f4se)
{
	if (a_f4se->IsEditor() || a_f4se->RuntimeVersion() != F4SE::RUNTIME_1_10_163) {
		return false;
	}
	Startup::Init(a_f4se, { .trampoline = true, .trampolineSize = 128 });

	// Checked against the 1.10.163 disassembly: AIProcess::SetEquippedItem, the condition for the fire
	// actions, the condition for the reload action, and AddInventoryItem, which would otherwise load
	// the gun's own ammo again whenever the player picks some up.
	const bool equip = HookCall(REL::ID(1200276), 0x1CA, ResetAmmo::Hook, ResetAmmo::original);
	const bool trigger = HookCall(REL::ID(857217), 0x6B6, TriggerCheck::Hook, TriggerCheck::original);
	const bool reload = HookCall(REL::ID(1089596), 0x16F, ReloadCheck::Hook, ReloadCheck::original);
	const bool pickup = HookCall(REL::ID(78185), 0xAA8, PickupCheck::Hook, PickupCheck::original);
	if (!equip || !trigger || !reload || !pickup) {
		REX::ERROR("this Fallout4.exe is not laid out as expected: equip {}, trigger {}, reload {}, pickup {}", equip, trigger, reload, pickup);
	}

	const auto save = F4SE::GetSerializationInterface();
	save->SetUniqueID('IMAS');
	save->SetSaveCallback([](const F4SE::SerializationInterface* a_save) { choices.Save(a_save); });
	save->SetLoadCallback([](const F4SE::SerializationInterface* a_save) { choices.Load(a_save); });
	save->SetRevertCallback([](const F4SE::SerializationInterface*) {
		choices.Clear();
		shells.Clear();
	});

	F4SE::GetMessagingInterface()->RegisterListener(OnMessage);

	// Returning false would unload the DLL while the game still calls its hooks.
	return true;
}
