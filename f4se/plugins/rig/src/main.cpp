#include "Json.h"
#include "Rules.h"

#include <AmmoSwitchAPI.h>
#include <GunSlotsAPI.h>
#include <LooseGunsAPI.h>
#include <GameThread.h>
#include <Startup.h>

#include <fstream>
#include <set>

// The PrismaUI header brings in Windows.h. Without this its ERROR macro breaks REX::ERROR.
#define NOGDI
#include "PrismaUI_F4_API.h"

namespace
{
	using Rules::ID;

	constexpr const char*      PAGE{ "Rig/index.html" };
	constexpr const char*      LAYOUTS_FILE{ "Data\\F4SE\\Plugins\\Rig_Layouts.txt" };
	constexpr std::string_view PLUGIN{ "IronManRig.esp" };
	constexpr RE::TESFormID    POUCH{ 0x803 };
	constexpr RE::TESFormID    STIMPAK{ 0x00023736 };
	constexpr RE::TESFormID    RADAWAY{ 0x00023742 };

	struct Rig
	{
		RE::TESObjectARMO* item;
		Rules::Layout      layout;
		ID                 original;  // local form of a shipped rig for legacy saves
	};
	std::vector<Rig>    rigs;  // filled once, before any save loads
	RE::TESBoundObject* pouchItem{ nullptr };

	GunSlots::Function  gunIDs{ nullptr };
	GunSlots::Function  gunSlots{ nullptr };
	LooseGuns::Function isLoose{ nullptr };
	AmmoSwitchAPI::Types ammoTypes{ nullptr };

	std::atomic_bool inGame{ false };
	std::atomic_bool limitAid{ true };
	std::atomic_bool limitGrenades{ true };
	std::atomic_bool ammoAtSettlements{ false };  // changing the ammo in a pouch
	std::atomic<float> packSeconds{ 3.0f };       // for each magazine
	bool             hooked{ false };
	bool             throwHooked{ false };

	// What Magazines may ask from any thread, and what a save writes. Never held while calling the game.
	std::mutex                         mutex;
	std::map<ID, Rules::Setup>         setups;  // by rig
	const Rig*                         worn{ nullptr };
	std::array<ID, Rules::GUN_SLOTS>   guns{};
	bool                               slotsKnown{ false };
	bool                               given{ false };  // the first rig
	Rules::Fight                       fight;
	ID                                 returns{ 0 };

	thread_local std::string refusal;

	const Rig* FindRig(ID a_form)
	{
		const auto it = std::ranges::find(rigs, a_form, [](const Rig& a_rig) { return a_rig.item->GetFormID(); });
		return it != rigs.end() ? &*it : nullptr;
	}

	// Needs the mutex.
	Rules::Setup& SetupOf(const Rig& a_rig)
	{
		return setups.try_emplace(a_rig.item->GetFormID(), Rules::DefaultSetup(a_rig.layout)).first->second;
	}

	// Needs the mutex.
	std::map<ID, std::uint32_t> ReachNow()
	{
		return worn ? Rules::Reach(&worn->layout, &SetupOf(*worn), STIMPAK) : Rules::Reach(nullptr, nullptr, STIMPAK);
	}

	// Needs the mutex.
	std::uint32_t GrenadesNow()
	{
		return worn ? Rules::Grenades(&worn->layout, &SetupOf(*worn)) : Rules::Grenades(nullptr, nullptr);
	}

	bool InFight()
	{
		const std::scoped_lock lock{ mutex };
		return fight.On();
	}

	std::string NameOf(const RE::TESForm& a_form)
	{
		return std::string{ RE::TESFullName::GetFullName(a_form) };
	}

	// ---- What the player carries ----

	template <class F>
	void ForEachStack(RE::PlayerCharacter& a_player, F a_visit)
	{
		const auto inventory = a_player.inventoryList;
		if (!inventory) {
			return;
		}
		const RE::BSAutoReadLock lock{ inventory->rwLock };
		for (std::uint32_t index = 0; index < inventory->data.size(); ++index) {
			const auto& item = inventory->data[index];
			if (!item.object) {
				continue;
			}
			std::uint32_t stackID = 0;
			for (auto stack = item.stackData.get(); stack; stack = stack->nextStack.get(), ++stackID) {
				a_visit(index, stackID, item, *stack);
			}
		}
	}

	struct Look
	{
		const Rig*                       worn{ nullptr };
		std::array<ID, Rules::GUN_SLOTS> guns{};
		bool                             slotsKnown{ false };
		bool                             hasGun{ false };
	};

	Look LookAt(RE::PlayerCharacter& a_player)
	{
		Look out;
		ForEachStack(a_player, [&](std::uint32_t, std::uint32_t, const RE::BGSInventoryItem& a_item, const RE::BGSInventoryItem::Stack& a_stack) {
			if (!out.hasGun) {
				const auto weapon = a_item.object->As<RE::TESObjectWEAP>();
				out.hasGun = weapon && Rules::CarriedGun(a_stack.count, weapon->IsGunWeapon(), weapon->IsThrownWeapon());
			}
			if (!out.worn && a_stack.IsEquipped() && a_item.object->Is(RE::ENUM_FORM_ID::kARMO)) {
				out.worn = FindRig(a_item.object->GetFormID());
			}
		});
		out.slotsKnown = gunIDs && gunIDs([](void* a_guns, const GunSlots::Gun* a_gun) {
			if (a_gun->slot < Rules::GUN_SLOTS) {
				(*static_cast<std::array<ID, Rules::GUN_SLOTS>*>(a_guns))[a_gun->slot] = a_gun->weapon;
			}
		}, &out.guns);
		return out;
	}

	void Apply(RE::PlayerCharacter& a_player, const Look& a_look)
	{
		const bool             powerArmor = RE::PowerArmor::ActorInPowerArmor(a_player);
		const std::scoped_lock lock{ mutex };
		guns = a_look.guns;
		slotsKnown = a_look.slotsKnown;
		if (powerArmor) {
			return;  // it takes off what is under it; the rig still counts
		}
		if (worn != a_look.worn) {
			REX::INFO("rig worn: {:08X}", a_look.worn ? a_look.worn->item->GetFormID() : 0);
			worn = a_look.worn;
		}
	}

	// ---- Equipping ----

	// The game's own reference to an entry of an inventory. It counts its users, so each one is given back.
	class ItemHandle
	{
	public:
		ItemHandle(RE::TESObjectREFR& a_owner, std::uint32_t a_index)
		{
			using func_t = void (*)(std::uint32_t*, const std::uint32_t*, std::uint32_t);
			static const REL::Relocation<func_t> func{ REL::ID(948534) };
			const std::uint32_t                  owner = a_owner.GetHandle().get_handle();
			func(&id, &owner, a_index);
		}

		~ItemHandle()
		{
			using func_t = void (*)(std::uint32_t*);
			static const REL::Relocation<func_t> func{ REL::ID(1214840) };
			func(&id);
		}

		ItemHandle(const ItemHandle&) = delete;
		ItemHandle& operator=(const ItemHandle&) = delete;

		const std::uint32_t* get() const { return &id; }

	private:
		std::uint32_t id{ 0xFFFFFFFF };
	};

	// What the Pip-Boy calls: equips one stack, or takes it off if it is on.
	bool ToggleEquip(RE::PlayerCharacter& a_player, std::uint32_t a_index, std::uint32_t a_stackID)
	{
		using func_t = bool (*)(RE::ActorEquipManager*, RE::Actor*, const std::uint32_t*, std::uint32_t, const RE::BGSEquipSlot*, bool, bool);
		static const REL::Relocation<func_t> func{ REL::ID(332489) };
		const auto                           manager = RE::ActorEquipManager::GetSingleton();
		const ItemHandle                     handle{ a_player, a_index };
		return manager && func(manager, &a_player, handle.get(), a_stackID, nullptr, true, false);
	}

	// Puts a rig on, or takes it off if it is on. While the screen has the game paused, the game doesn't notice
	// clashing armor by itself, so that comes off first.
	void Wear(RE::PlayerCharacter& a_player, const RE::TESObjectARMO& a_rig)
	{
		using Place = std::pair<std::uint32_t, std::uint32_t>;
		const auto find = [&](auto a_fits) {
			std::optional<Place> found;
			ForEachStack(a_player, [&](std::uint32_t a_index, std::uint32_t a_stackID, const RE::BGSInventoryItem& a_item, const RE::BGSInventoryItem::Stack& a_stack) {
				if (!found && a_fits(*a_item.object, a_stack.IsEquipped())) {
					found = Place{ a_index, a_stackID };
				}
			});
			return found;
		};
		const auto on = find([&](const RE::TESBoundObject& a_object, bool a_worn) { return a_worn && &a_object == &a_rig; });
		if (on) {
			REX::INFO("take off {:08X}: {}", a_rig.GetFormID(), ToggleEquip(a_player, on->first, on->second) ? "accepted" : "refused by the game");
			return;
		}
		for (int i = 0; i < 4; ++i) {
			const auto clash = find([&](const RE::TESBoundObject& a_object, bool a_worn) {
				const auto armor = a_worn ? a_object.As<RE::TESObjectARMO>() : nullptr;
				return armor && (armor->bipedModelData.bipedObjectSlots & a_rig.bipedModelData.bipedObjectSlots) != 0;
			});
			if (!clash || !ToggleEquip(a_player, clash->first, clash->second)) {
				break;
			}
		}
		if (const auto carried = find([&](const RE::TESBoundObject& a_object, bool a_worn) { return !a_worn && &a_object == &a_rig; })) {
			REX::INFO("put on {:08X}: {}", a_rig.GetFormID(), ToggleEquip(a_player, carried->first, carried->second) ? "accepted" : "refused by the game");
		}
	}

	// ---- The limits in a fight ----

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

	// The player is about to use an aid item. False, with the reason in "refusal", if it isn't within reach.
	bool MayUse(RE::PlayerCharacter& a_player, const RE::TESBoundObject& a_aid)
	{
		if (!limitAid || !hooked || !inGame) {
			return true;
		}
		const auto id = a_aid.GetFormID();
		const auto carried = a_player.GetInventoryObjectCount(&a_aid);
		using Answer = Rules::Fight::Answer;
		auto       answer = Answer::kYes;
		bool       rig = false;
		{
			const std::scoped_lock lock{ mutex };
			if (!fight.On()) {
				return true;
			}
			rig = worn != nullptr;
			answer = fight.Use(id, carried);
		}
		const auto name = NameOf(a_aid);
		const bool allowed = answer == Answer::kYes;
		if (answer == Answer::kNotOnRig) {
			refusal = std::format("You can't reach your {} in a fight.", name);
		} else if (answer == Answer::kNoneLeft) {
			refusal = std::format("No {} left {}.", name, rig ? "on your rig" : "in your pockets");
		} else if (answer == Answer::kBusy) {
			refusal = std::format("One {} at a time.", name);
		}
		REX::INFO("use {:08X} in a fight: {}", id, allowed ? "allowed" : "refused, " + refusal);
		return allowed;
	}

	// The game asks this before the Pip-Boy, a quick key, the container menu or the inventory panel equips or uses something.
	// An answer it doesn't know makes it show its general message, which RefusalText replaces.
	struct CanEquip
	{
		using Result = RE::ActorEquipManager::CanEquipResult;
		static constexpr auto OUT_OF_REACH{ static_cast<Result>(101) };  // Field Inventory uses 100

		static Result Hook(RE::ActorEquipManager* a_manager, RE::Actor* a_actor, const std::uint32_t& a_handleID, std::uint32_t a_stackID)
		{
			refusal.clear();
			const auto result = original(a_manager, a_actor, a_handleID, a_stackID);
			const auto player = RE::PlayerCharacter::GetSingleton();
			if (result != Result::kSuccess || !player || a_actor != player) {
				return result;
			}
			const auto inventory = RE::BGSInventoryInterface::GetSingleton();
			const auto item = inventory ? inventory->RequestInventoryItem(a_handleID) : nullptr;
			const auto object = item ? item->object : nullptr;
			if (!object) {
				return result;
			}
			if (object->Is(RE::ENUM_FORM_ID::kALCH)) {
				return MayUse(*player, *object) ? result : OUT_OF_REACH;
			}
			if (object->Is(RE::ENUM_FORM_ID::kARMO) && FindRig(object->GetFormID()) && InFight()) {
				refusal = "You can't change your rig in a fight.";
				return OUT_OF_REACH;
			}
			return result;
		}

		static inline Result (*original)(RE::ActorEquipManager*, RE::Actor*, const std::uint32_t&, std::uint32_t){ nullptr };
	};

	struct RefusalText
	{
		static void Hook(const char* a_message, const char* a_sound, bool a_throttle, bool a_warning)
		{
			const auto text = std::exchange(refusal, {});
			original(text.empty() ? a_message : text.c_str(), a_sound, a_throttle, a_warning);
		}

		static inline void (*original)(const char*, const char*, bool, bool){ nullptr };
	};

	// The two buttons on the Pip-Boy's status page use the item without asking the question above.
	template <RE::TESFormID Item>
	struct StatusButton
	{
		static void Hook(void* a_this)
		{
			const auto player = RE::PlayerCharacter::GetSingleton();
			const auto aid = RE::TESForm::GetFormByID<RE::AlchemyItem>(Item);
			if (player && aid && !MayUse(*player, *aid)) {
				RE::SendHUDMessage::ShowHUDMessage(std::exchange(refusal, {}).c_str(), nullptr, false, false);
				return;
			}
			original(a_this);
		}

		static inline void (*original)(void*){ nullptr };
	};

	// The grenade or mine that the throw key would throw.
	const RE::TESObjectWEAP* EquippedGrenade(const RE::Actor& a_player)
	{
		const auto process = a_player.currentProcess;
		if (!process || !process->middleHigh) {
			return nullptr;
		}
		const RE::BSAutoLock lock{ process->middleHigh->equippedItemsLock };
		for (const auto& equipped : process->middleHigh->equippedItems) {
			const auto weapon = equipped.item.object ? equipped.item.object->As<RE::TESObjectWEAP>() : nullptr;
			if (weapon && weapon->IsThrownWeapon()) {
				return weapon;
			}
		}
		return nullptr;
	}

	bool MayThrow(RE::PlayerCharacter& a_player)
	{
		const auto grenade = limitGrenades && inGame ? EquippedGrenade(a_player) : nullptr;
		if (!grenade) {
			return true;
		}
		const auto carried = a_player.GetInventoryObjectCount(grenade);
		bool       allowed = true;
		bool       rig = false;
		{
			const std::scoped_lock lock{ mutex };
			if (!fight.On()) {
				return true;
			}
			rig = worn != nullptr;
			allowed = fight.Throw(grenade->GetFormID(), carried);
		}
		REX::INFO("throw {:08X} in a fight: {}", grenade->GetFormID(), allowed ? "allowed" : "refused");
		if (!allowed) {
			RE::SendHUDMessage::ShowHUDMessage(rig ? "No grenade left on your rig." : "No grenade left in your pockets.", nullptr, false, false);
		}
		return allowed;
	}

	// The key that bashes when pressed and throws when held. After 0.3 seconds it asks whether the player can throw now.
	struct ThrowKey
	{
		static void Hook(RE::MeleeThrowHandler* a_this, const RE::ButtonEvent* a_event)
		{
			refused = false;
			original(a_this, a_event);
			if (refused) {
				a_this->buttonHoldDebounce = true;  // or it asks again each frame, and bashes when the key is let go
			}
		}

		static bool CanThrow(void* a_controls, std::uint32_t a_action)
		{
			const auto player = RE::PlayerCharacter::GetSingleton();
			if (!canThrow(a_controls, a_action)) {
				return false;
			}
			refused = player && !MayThrow(*player);
			return !refused;
		}

		static inline bool                             refused{ false };
		static inline bool (*canThrow)(void*, std::uint32_t){ nullptr };
		static inline REL::Relocation<decltype(&Hook)> original;
	};

	// ---- The screen ----

	PRISMA_UI_API::IVPrismaUI11*          prisma{ nullptr };
	PrismaView                            view{ 0 };
	bool                                  pageReady{ false };
	bool                                  open{ false };
	std::chrono::steady_clock::time_point closedAt{};
	int                                   opening{ 0 };  // frames until the screen opens, 0 if it isn't asked to

	std::string RigJson(const Rig& a_rig)
	{
		return std::format("{{\"id\":{},\"name\":{},\"magazines\":{},\"stimpaks\":{},\"aid\":{},\"extra\":{},\"grenades\":{}}}", a_rig.item->GetFormID(),
			JsonText(NameOf(*a_rig.item)), a_rig.layout.magazines, a_rig.layout.stimpaks, a_rig.layout.aid, a_rig.layout.extra, a_rig.layout.grenades);
	}

	// "chem", "food" (and drink) or "other", because chems come first in the list.
	const char* AidKind(const RE::AlchemyItem& a_aid)
	{
		return a_aid.HasKeywordID(0x0F4AE7) ? "chem" : a_aid.HasKeywordID(0x055ECC) || a_aid.HasKeywordID(0x0F4AEC) ? "food" : "other";
	}

	bool MayChangeAmmo(RE::PlayerCharacter& a_player)
	{
		return !ammoAtSettlements || RE::Workshop::FindNearestValidWorkshop(a_player);
	}

	std::string BuildJson(RE::PlayerCharacter& a_player)
	{
		const auto join = [](std::string& a_list, std::string_view a_entry) {
			a_list += a_list.empty() ? "" : ",";
			a_list += a_entry;
		};

		std::string   carriedRigs, carriedAid;
		std::uint32_t carriedGrenades = 0;
		std::set<ID>  seen;
		std::vector<const RE::AlchemyItem*> aidItems;
		ForEachStack(a_player, [&](std::uint32_t, std::uint32_t a_stackID, const RE::BGSInventoryItem& a_item, const RE::BGSInventoryItem::Stack& a_stack) {
			const auto id = a_item.object->GetFormID();
			if (const auto weapon = a_item.object->As<RE::TESObjectWEAP>(); weapon && weapon->IsThrownWeapon()) {
				carriedGrenades += a_stack.count;
			}
			if (const auto rig = FindRig(id); rig && seen.insert(id).second) {
				join(carriedRigs, RigJson(*rig));
			} else if (const auto aid = a_item.object->As<RE::AlchemyItem>(); aid && id != STIMPAK && aid->GetPlayable(a_item.GetInstanceData(a_stackID)) && seen.insert(id).second) {
				aidItems.push_back(aid);
			}
		});
		for (const auto aid : aidItems) {
			if (const auto name = NameOf(*aid); !name.empty()) {
				join(carriedAid, std::format("{{\"id\":{},\"name\":{},\"count\":{},\"kind\":\"{}\"}}", aid->GetFormID(), JsonText(name), a_player.GetInventoryObjectCount(aid), AidKind(*aid)));
			}
		}

		struct SlotGun
		{
			GunSlots::Gun gun;
			std::string   name;
		};
		std::vector<SlotGun> slotGuns;
		const bool           slots = gunSlots && gunSlots([](void* a_list, const GunSlots::Gun* a_gun) {
			if (a_gun->slot < Rules::GUN_SLOTS) {
				static_cast<std::vector<SlotGun>*>(a_list)->push_back({ *a_gun, a_gun->name ? a_gun->name : "" });
			}
		}, &slotGuns);
		std::array<ID, Rules::GUN_SLOTS> forms{};
		for (const auto& slot : slotGuns) {
			forms[slot.gun.slot] = slot.gun.weapon;
		}

		const Rig*         rig = nullptr;
		Rules::Setup       setup;
		Rules::Fight       now;
		{
			const std::scoped_lock lock{ mutex };
			rig = worn;
			setup = worn ? SetupOf(*worn) : Rules::Setup{};
			now = fight;
		}

		std::string gunList;
		for (const auto& [gun, name] : slotGuns) {
			const auto ammo = gun.ammo ? RE::TESForm::GetFormByID<RE::TESAmmo>(gun.ammo) : nullptr;
			const bool magazines = gun.capacity > 1 && ammo && ammo->data.health == 0 && !(isLoose && isLoose(gun.weapon));
			// Only with more than one, because then there is something to choose.
			std::vector<ID> types;
			if (magazines && ammoTypes) {
				ammoTypes(gun.ammo, [](void* a_list, ID a_type) { static_cast<std::vector<ID>*>(a_list)->push_back(a_type); }, &types);
			}
			std::string typeList;
			for (const auto type : types) {
				if (const auto form = RE::TESForm::GetFormByID<RE::TESAmmo>(type)) {
					join(typeList, std::format("{{\"id\":{},\"name\":{},\"count\":{}}}", type == gun.ammo ? 0 : type, JsonText(NameOf(*form)), a_player.GetInventoryObjectCount(form)));
				}
			}
			join(gunList, std::format("{{\"slot\":{},\"name\":{},\"capacity\":{},\"ammo\":{},\"rounds\":{},\"spares\":{},\"types\":[{}]}}", gun.slot, JsonText(name), gun.capacity,
				JsonText(ammo ? NameOf(*ammo) : ""), ammo ? a_player.GetInventoryObjectCount(ammo) : 0,
				magazines ? static_cast<std::int32_t>(Rules::Magazines(rig ? &setup : nullptr, forms, gun.weapon, gun.capacity)) : -1, typeList));
		}

		const auto  reach = Rules::Reach(rig ? &rig->layout : nullptr, rig ? &setup : nullptr, STIMPAK);
		std::string magazines, loads, packing, aid, left;
		for (const auto& pouch : setup.magazines) {
			join(magazines, std::to_string(pouch.use));
			join(loads, std::to_string(pouch.ammo));
			join(packing, std::to_string(static_cast<int>(std::ceil(pouch.packing))));
		}
		for (const auto id : setup.aid) {
			const auto item = id ? RE::TESForm::GetFormByID<RE::AlchemyItem>(id) : nullptr;
			join(aid, item ? std::format("{{\"id\":{},\"name\":{},\"count\":{}}}", id, JsonText(NameOf(*item)), a_player.GetInventoryObjectCount(item)) : "null");
		}
		for (const auto& [id, item] : now.Items()) {
			join(left, std::format("\"{}\":{}", id, now.Left(id)));
		}

		const auto grenade = EquippedGrenade(a_player);
		const auto stimpak = RE::TESForm::GetFormByID<RE::AlchemyItem>(STIMPAK);
		const auto color = [](const char* a_name, std::int32_t a_default) {
			const auto setting = RE::GetINISetting(a_name);
			return std::clamp(setting ? setting->GetInt() : a_default, 0, 255);
		};
		return std::format("{{\"color\":[{},{},{}],\"fight\":{},\"limit\":{},\"slots\":{},\"rig\":{},\"rigs\":[{}],\"guns\":[{}],\"pouches\":[{}],\"loads\":[{}],\"packing\":[{}],\"ammoHere\":{},"
						   "\"stimpaks\":{{\"id\":{},\"most\":{},\"carried\":{},\"pouches\":{}}},"
						   "\"grenades\":{{\"most\":{},\"carried\":{},\"pouches\":{},\"left\":{},\"limit\":{},\"name\":{}}},\"aid\":[{}],\"left\":{{{}}},\"spare\":{},\"added\":{},\"carried\":[{}]}}",
			color("iHUDColorR:Interface", 18), color("iHUDColorG:Interface", 255), color("iHUDColorB:Interface", 21),
			now.On(), limitAid && hooked, slots, rig ? RigJson(*rig) : "null", carriedRigs, gunList, magazines, loads, packing, MayChangeAmmo(a_player),
			STIMPAK, reach.at(STIMPAK), stimpak ? a_player.GetInventoryObjectCount(stimpak) : 0, setup.stimpakPouches,
			Rules::Grenades(rig ? &rig->layout : nullptr, rig ? &setup : nullptr), carriedGrenades, setup.grenadePouches, now.GrenadesLeft(),
			limitGrenades && throwHooked, JsonText(grenade ? NameOf(*grenade) : ""), aid, left,
			pouchItem ? a_player.GetInventoryObjectCount(pouchItem) : 0, rig ? Rules::Added(rig->layout, setup) : 0, carriedAid);
	}

	// The game may be paused, and then PlayerUpdate doesn't look at the player.
	std::string State(RE::PlayerCharacter& a_player)
	{
		Apply(a_player, LookAt(a_player));
		return BuildJson(a_player);
	}

	void Send()
	{
		const auto player = RE::PlayerCharacter::GetSingleton();
		if (!player || !open || !prisma->IsValid(view)) {
			return;
		}
		const auto json = State(*player);
		prisma->InteropCall(view, "showRig", json.c_str());
		REX::INFO("sent {} bytes: {}", json.size(), json.substr(0, 1500));
	}

	void Close()
	{
		opening = 0;
		if (!open) {
			return;
		}
		open = false;
		closedAt = std::chrono::steady_clock::now();
		if (prisma->IsValid(view)) {
			prisma->Unfocus(view);
			prisma->Hide(view);
		}
		REX::INFO("closed");
	}

	// Runs a change to the worn rig's setup, unless a fight is on, and shows the result.
	template <class F>
	void Change(const char* a_what, F a_change)
	{
		bool done = false;
		{
			const std::scoped_lock lock{ mutex };
			if (worn && !fight.On()) {
				done = a_change(worn->layout, SetupOf(*worn));
			}
		}
		REX::INFO("{}: {}", a_what, done ? "done" : "refused");
		Send();
	}

	// "pouch gun ammo": whose magazines a pouch holds, and the ammo in them. 0 or none is the gun's standard ammo.
	void OnPouch(const char* a_text, void*)
	{
		std::array<std::uint32_t, 3> values{};
		std::array<std::uint32_t, 2> two{};
		const auto                   player = RE::PlayerCharacter::GetSingleton();
		if (!a_text || !player) {
			return;
		}
		if (ParseNumbers(a_text, two)) {
			values = { two[0], two[1], 0 };
		} else if (!ParseNumbers(a_text, values)) {
			return;
		}
		if (values[2] != 0 && !RE::TESForm::GetFormByID<RE::TESAmmo>(values[2])) {
			return;
		}
		const bool here = MayChangeAmmo(*player);
		Change("assign a pouch", [&](const Rules::Layout&, Rules::Setup& a_setup) {
			if (!here && values[1] != 0 && values[0] < a_setup.magazines.size() && a_setup.magazines[values[0]].ammo != values[2]) {
				return false;
			}
			return Rules::Assign(a_setup, values[0], values[1], values[2], packSeconds);
		});
	}

	// "pouch item": what a consumable pouch holds, 0 for nothing.
	void OnAid(const char* a_text, void*)
	{
		std::array<std::uint32_t, 2> values;
		if (!a_text || !ParseNumbers(a_text, values) ||
			(values[1] != 0 && (values[1] == STIMPAK || !RE::TESForm::GetFormByID<RE::AlchemyItem>(values[1])))) {
			return;
		}
		Change("fill a pouch", [&](const Rules::Layout&, Rules::Setup& a_setup) {
			if (values[0] >= a_setup.aid.size()) {
				return false;
			}
			a_setup.aid[values[0]] = values[1];
			return true;
		});
	}

	// "kind": sews one of the carried pouches on.
	void OnAdd(const char* a_text, void*)
	{
		std::array<std::uint32_t, 1> kind;
		const auto                   player = RE::PlayerCharacter::GetSingleton();
		if (!player || !pouchItem || !a_text || !ParseNumbers(a_text, kind) || kind[0] > 3 || player->GetInventoryObjectCount(pouchItem) == 0) {
			return;
		}
		bool done = false;
		Change("add a pouch", [&](const Rules::Layout& a_layout, Rules::Setup& a_setup) {
			return done = Rules::Add(a_layout, a_setup, static_cast<Rules::Pouch>(kind[0]));
		});
		if (done) {
			RE::TESObjectREFR::RemoveItemData data{ pouchItem, 1 };
			player->RemoveItem(data);
			Send();
		}
	}

	// "kind index": takes an added pouch off again.
	void OnRemove(const char* a_text, void*)
	{
		std::array<std::uint32_t, 2> values;
		const auto                   player = RE::PlayerCharacter::GetSingleton();
		if (!player || !pouchItem || !a_text || !ParseNumbers(a_text, values) || values[0] > 3) {
			return;
		}
		bool done = false;
		Change("remove a pouch", [&](const Rules::Layout& a_layout, Rules::Setup& a_setup) {
			return done = Rules::Remove(a_layout, a_setup, static_cast<Rules::Pouch>(values[0]), values[1]);
		});
		if (done) {
			player->AddObjectToContainer(pouchItem, nullptr, 1, nullptr, RE::ITEM_REMOVE_REASON::kNone);
			Send();
		}
	}

	// Puts a carried rig on, or takes the worn one off.
	void OnWear(const char* a_text, void*)
	{
		std::array<std::uint32_t, 1> form;
		const auto                   player = RE::PlayerCharacter::GetSingleton();
		if (!player || !a_text || !ParseNumbers(a_text, form)) {
			return;
		}
		if (const auto rig = FindRig(form[0]); rig && !InFight()) {
			Wear(*player, *rig->item);
		}
		Send();
	}

	// What our page and the inventory panel can ask for.
	struct Command
	{
		const char* name;
		void (*run)(const char*, void*);
	};
	constexpr std::array COMMANDS{ Command{ "gamePouch", OnPouch }, Command{ "gameAid", OnAid }, Command{ "gameAdd", OnAdd },
		Command{ "gameRemove", OnRemove }, Command{ "gameWear", OnWear } };

	void OnPageReady(PrismaView a_view)
	{
		prisma->RegisterConsoleCallback(a_view, [](PrismaView, PRISMA_UI_API::ConsoleMessageLevel, const char* a_message) {
			REX::INFO("page: {}", a_message ? a_message : "");
		});
		for (const auto& command : COMMANDS) {
			prisma->BindGameThreadUIEvent(a_view, command.name, command.run, nullptr);
		}
		prisma->BindGameThreadUIEvent(a_view, "gameRefresh", [](const char*, void*) { Send(); }, nullptr);
		prisma->BindGameThreadUIEvent(a_view, "gameClose", [](const char*, void*) { Close(); }, nullptr);
		pageReady = true;
		REX::INFO("page ready");
	}

	void EnsureView()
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

	void Toggle()
	{
		using namespace std::chrono_literals;

		if (open) {
			Close();
			return;
		}
		// The page closes itself on the same key, and that press may arrive here as well.
		if (std::chrono::steady_clock::now() - closedAt < 300ms) {
			return;
		}
		const auto ui = RE::UI::GetSingleton();
		if (!inGame || !prisma || !ui || ui->GameIsPaused() || ui->GetMenuOpen("PipboyMenu") || ui->GetMenuOpen("WorkshopMenu") ||
			ui->GetMenuOpen("DialogueMenu") ||
			// the workbenches, where a name can have an H in it
			ui->GetMenuOpen("ExamineMenu") || ui->GetMenuOpen("RobotModMenu") || ui->GetMenuOpen("PowerArmorModMenu") ||
			prisma->IsAnyPanelVisible(view)) {
			return;
		}
		EnsureView();
		if (!view || !pageReady) {
			RE::SendHUDMessage::ShowHUDMessage("The rig screen is still loading", nullptr, false, false);
			return;
		}
		prisma->Show(view);
		if (!prisma->Focus(view, true)) {
			REX::ERROR("PrismaUI did not give the screen the keyboard and mouse");
			prisma->Hide(view);
			return;
		}
		open = true;
		REX::INFO("opened");
		Send();
	}

	// ---- Settings ----

	std::atomic_int key{ 0 };
	bool            giveRig{ true };

	void LoadSettings()
	{
		// In the order of the dropdown in MCM's config.json. Windows virtual key codes.
		static constexpr std::array<std::int32_t, 15> KEYS{ 0, 'B', 'F', 'G', 'H', 'K', 'L', 'N', 'O', 'P', 'U', 'V', 'X', 'Y', 'Z' };

		// MCM's own layout: shipped defaults, then what the player changed. Works without MCM.
		const auto read = [](const char* a_key, std::int32_t a_default) {
			const auto value = static_cast<std::int32_t>(REX::W32::GetPrivateProfileIntA("Rig", a_key, a_default, ".\\Data\\MCM\\Config\\Rig\\settings.ini"));
			return static_cast<std::int32_t>(REX::W32::GetPrivateProfileIntA("Rig", a_key, value, ".\\Data\\MCM\\Settings\\Rig.ini"));
		};
		const auto index = read("iKey", 4);
		key = index >= 0 && index < static_cast<std::int32_t>(KEYS.size()) ? KEYS[static_cast<std::size_t>(index)] : 0;
		limitAid = Rules::LimitEnabled(read("bLimitAid", 1) != 0, rigs.size());
		limitGrenades = Rules::LimitEnabled(read("bLimitGrenades", 1) != 0, rigs.size());
		ammoAtSettlements = read("iAmmoWhere", 0) == 1;
		packSeconds = static_cast<float>(std::clamp(read("iPackSeconds", 3), 0, 60));
		REX::INFO("the ammo in a pouch can be changed {}, {} seconds for each magazine", ammoAtSettlements ? "at settlements" : "anywhere", packSeconds.load());
		giveRig = read("bGiveRig", 1) != 0;
		REX::INFO("key {} opens the rig, aid in a fight is {}, grenades are {}", key.load(), limitAid ? "limited" : "free", limitGrenades ? "limited" : "free");
	}

	void LoadLayouts()
	{
		const auto    data = RE::TESDataHandler::GetSingleton();
		std::ifstream file{ LAYOUTS_FILE };
		for (std::string line; data && std::getline(file, line);) {
			const auto entry = Rules::ParseLine(line);
			if (!entry) {
				continue;
			}
			if (const auto armor = data->LookupForm<RE::TESObjectARMO>(entry->form, entry->plugin)) {
				rigs.push_back({ armor, entry->layout, entry->plugin == PLUGIN ? entry->form : 0u });
			} else {
				REX::WARN("{:06X} in {} is not armor in this game", entry->form, entry->plugin);
			}
		}
		pouchItem = data ? data->LookupForm<RE::TESObjectMISC>(POUCH, PLUGIN) : nullptr;
		REX::INFO("{} rigs, pouches {}", rigs.size(), pouchItem ? "found" : "missing");
	}

	// ---- Each frame ----

	// The first rig, once the player has a gun to carry magazines for.
	void GiveFirst(RE::PlayerCharacter& a_player, bool a_hasGun)
	{
		{
			const std::scoped_lock lock{ mutex };
			if (given || !giveRig || rigs.empty() || !a_hasGun || fight.On()) {
				return;
			}
			given = true;
			if (worn) {
				return;
			}
		}
		const auto item = rigs.front().item;
		if (a_player.GetInventoryObjectCount(item) == 0) {
			a_player.AddObjectToContainer(item, nullptr, 1, nullptr, RE::ITEM_REMOVE_REASON::kNone);
		}
		Wear(a_player, *item);
		REX::INFO("gave {:08X}", item->GetFormID());
	}

	void ReturnPouches(RE::PlayerCharacter& a_player)
	{
		if (!pouchItem) {
			return;
		}
		ID count = 0;
		{
			const std::scoped_lock lock{ mutex };
			count = std::exchange(returns, 0u);
		}
		if (count) {
			a_player.AddObjectToContainer(pouchItem, nullptr, static_cast<std::int32_t>(count), nullptr, RE::ITEM_REMOVE_REASON::kNone);
		}
	}

	struct PlayerUpdate
	{
		static void Hook(RE::PlayerCharacter* a_player, float a_delta)
		{
			original(a_player, a_delta);
			GameThread::Check("player update");
			if (!inGame || !a_player) {
				return;
			}
			if (opening > 0 && !open) {
				const auto ui = RE::UI::GetSingleton();
				if (ui && !ui->GameIsPaused() && --opening == 0) {
					Toggle();
				}
			}
			const bool combat = a_player->IsInCombat();
			waited += a_delta;
			if (waited >= 0.25f || (combat && !InFight())) {
				waited = 0.0f;
				const auto look = LookAt(*a_player);
				Apply(*a_player, look);
				ReturnPouches(*a_player);
				GiveFirst(*a_player, look.hasGun);
			}
			Fight(*a_player, a_delta, combat);
			if (!combat) {
				const std::scoped_lock lock{ mutex };
				if (worn && !fight.On() && Rules::Pack(SetupOf(*worn), a_delta)) {
					REX::INFO("the magazines with other ammo are filled");
				}
			}
		}

		static void Fight(RE::PlayerCharacter& a_player, float a_delta, bool combat)
		{
			std::map<ID, std::uint32_t> counts;
			{
				const std::scoped_lock lock{ mutex };
				if (!combat && !fight.On()) {
					return;
				}
				for (const auto& [id, item] : fight.Items()) {
					counts[id] = 0;
				}
				for (const auto& [id, carried] : fight.Thrown()) {
					counts[id] = 0;
				}
				if (!fight.On()) {
					counts = ReachNow();
				}
			}
			for (auto& [id, count] : counts) {
				const auto form = RE::TESForm::GetFormByID(id);
				const auto item = form && (form->Is(RE::ENUM_FORM_ID::kALCH) || form->Is(RE::ENUM_FORM_ID::kWEAP)) ? static_cast<const RE::TESBoundObject*>(form) : nullptr;
				count = item ? a_player.GetInventoryObjectCount(item) : 0;
			}
			std::string text;
			{
				const std::scoped_lock lock{ mutex };
				if (!fight.Update(combat, a_delta, ReachNow, GrenadesNow(), [&](ID a_id) { const auto it = counts.find(a_id); return it != counts.end() ? it->second : 0u; })) {
					return;
				}
				if (combat) {
					text = std::format(" {} grenades", fight.GrenadesLeft());
				}
				for (const auto& [id, item] : fight.Items()) {
					text += std::format(" {:08X}: {} of {}", id, item.left, item.carried);
				}
			}
			REX::INFO("fight {}{}", combat ? "started, within reach" : "over, everything is refilled", text);
		}

		static inline float                            waited{ 0.0f };
		static inline REL::Relocation<decltype(&Hook)> original;
	};

	// ---- Saving ----

	constexpr std::uint32_t RECORD{ 'RIGS' };
	constexpr std::uint32_t VERSION{ 4 };  // 2 added grenades, 3 records layout, pending returns and worn rig, 4 the ammo in each pouch

	void Save(const F4SE::SerializationInterface* a_save)
	{
		const std::scoped_lock lock{ mutex };
		if (setups.size() > Rules::RECORD_LIMIT || fight.Items().size() > Rules::RECORD_LIMIT || !a_save->OpenRecord(RECORD, VERSION)) {
			REX::ERROR("could not save the rigs");
			return;
		}
		bool ok = true;
		const auto write = [&](std::size_t a_value) {
			ok = ok && a_save->WriteRecordData(static_cast<std::uint32_t>(a_value));
		};
		write(given);
		write(setups.size());
		for (const auto& [form, setup] : setups) {
			const auto rig = FindRig(form);
			if (!rig) {
				REX::ERROR("missing rig layout while saving");
				return;
			}
			write(form);
			write(setup.stimpakPouches);
			write(setup.grenadePouches);
			write(setup.magazines.size());
			for (const auto& pouch : setup.magazines) {
				write(pouch.use);
			}
			for (const auto& pouch : setup.magazines) {
				write(pouch.ammo);
			}
			write(setup.aid.size());
			for (const auto item : setup.aid) {
				write(item);
			}
			write(rig->layout.magazines);
			write(rig->layout.aid);
		}
		write(fight.On());
		write(fight.Items().size());
		for (const auto& [id, item] : fight.Items()) {
			write(id);
			write(item.left);
			write(item.carried);
		}
		write(fight.GrenadesLeft());
		write(returns);
		write(worn ? worn->item->GetFormID() : 0);
		if (!ok) {
			REX::ERROR("could not finish saving rigs");
		}
	}

	void Revert(const F4SE::SerializationInterface*)
	{
		const std::scoped_lock lock{ mutex };
		setups.clear();
		worn = nullptr;
		guns = {};
		slotsKnown = false;
		given = false;
		returns = 0;
		fight.Restore(false, {}, 0);
	}

	void LoadRecord(const F4SE::SerializationInterface* a_save, std::uint32_t a_version, std::uint32_t a_length)
	{
		auto saved = Rules::ReadRecord(a_version, a_length,
			[a_save](ID& a_value) { return a_save->ReadRecordData(a_value) == sizeof(a_value); },
			[a_save](ID a_id) { return a_save->ResolveFormID(a_id).value_or(0); },
			FindRig);
		if (!saved) {
			Revert(a_save);
			REX::ERROR("discarded incomplete or invalid rig record");
			return;
		}
		const std::scoped_lock lock{ mutex };
		given = saved->given;
		returns = saved->returns;
		// Apply keeps this while in power armor and follows equipment again on exit.
		worn = FindRig(saved->worn);
		setups = std::move(saved->setups);
		fight = std::move(saved->fight);
		REX::INFO("loaded {} rig setups{}", setups.size(), fight.On() ? ", in a fight" : "");
	}

	void Load(const F4SE::SerializationInterface* a_save)
	{
		Revert(a_save);
		std::uint32_t type = 0, version = 0, length = 0;
		while (a_save->GetNextRecordInfo(type, version, length)) {
			if (type == RECORD && version >= 1 && version <= VERSION) {
				LoadRecord(a_save, version, length);
			}
		}
	}

	// ---- Start ----

	// MCM opens from the pause menu and saves each change right away.
	class MenuSink : public RE::BSTEventSink<RE::MenuOpenCloseEvent>
	{
		RE::BSEventNotifyControl ProcessEvent(const RE::MenuOpenCloseEvent& a_event, RE::BSTEventSource<RE::MenuOpenCloseEvent>*) override
		{
			if (!a_event.opening && a_event.menuName == std::string_view{ "PauseMenu" }) {
				GameThread::AddTask("settings", LoadSettings);
			}
			return RE::BSEventNotifyControl::kContinue;
		}
	};

	class KeyHandler : public RE::BSInputEventUser
	{
		// Only listens. Answering false leaves the key to everything else that uses it.
		bool ShouldHandleEvent(const RE::InputEvent* a_event) override
		{
			const auto button = a_event ? a_event->As<RE::ButtonEvent>() : nullptr;
			if (key != 0 && button && button->device == RE::INPUT_DEVICE::kKeyboard && button->idCode == key && button->QJustPressed()) {
				GameThread::AddTask("rig key", Toggle);
			}
			return false;
		}
	};

	void Start()
	{
		LoadLayouts();
		if (rigs.empty()) {
			REX::WARN("No armor layouts resolved from Rig_Layouts.txt, so aid and grenade limits are disabled");
		}
		LoadSettings();
		gunSlots = GunSlots::Request();
		gunIDs = GunSlots::RequestIDs();
		if (!gunIDs) {
			gunIDs = gunSlots;  // Field Inventory before 0.21.11
		}
		if (!gunSlots) {
			REX::WARN("FieldInventory.dll is missing or older than 0.9.0, so magazine pouches do nothing");
		}
		isLoose = LooseGuns::Request();
		ammoTypes = AmmoSwitchAPI::RequestTypes();
		prisma = PRISMA_UI_API::RequestPluginAPI<PRISMA_UI_API::IVPrismaUI11>();
		if (!prisma) {
			REX::ERROR("PrismaUI is missing or older than this needs, so the rig screen is off");
		}
		static KeyHandler handler;
		if (const auto controls = RE::MenuControls::GetSingleton()) {
			controls->RegisterHandler(&handler);
		}
		static MenuSink menuSink;
		if (const auto ui = RE::UI::GetSingleton()) {
			ui->RegisterSink(&menuSink);
		}
		REL::Relocation<std::uintptr_t> vtable{ RE::PlayerCharacter::VTABLE[0] };
		PlayerUpdate::original = vtable.write_vfunc(0xCF, PlayerUpdate::Hook);
		REX::INFO("ready");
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
			inGame = false;
			if (prisma) {
				Close();
			}
			break;
		case F4SE::MessagingInterface::kPostLoadGame:
		case F4SE::MessagingInterface::kNewGame:
			inGame = true;
			EnsureView();
			break;
		default:
			break;
		}
	}
}

// Field Inventory may wrap our HUD hook. Same thread only, copy before forwarding the message.
extern "C" __declspec(dllexport) const char* Rig_PendingRefusal()
{
	return refusal.empty() ? nullptr : refusal.c_str();
}

// Only from the player update. Magazines can reach a new pouch before our own update runs.
extern "C" __declspec(dllexport) void Rig_RefreshSlots(RE::PlayerCharacter* a_player)
{
	if (inGame && a_player) {
		Apply(*a_player, LookAt(*a_player));
	}
}

// See include/RigAPI.h.
extern "C" __declspec(dllexport) std::int32_t Rig_Magazines(std::uint32_t a_weapon, std::uint32_t a_capacity)
{
	const std::scoped_lock lock{ mutex };
	if (!inGame || !slotsKnown || rigs.empty()) {
		return -1;
	}
	return static_cast<std::int32_t>(Rules::Magazines(worn ? &SetupOf(*worn) : nullptr, guns, a_weapon, a_capacity));
}

extern "C" __declspec(dllexport) std::int32_t Rig_Loads(std::uint32_t a_weapon, std::uint32_t a_capacity, std::uint32_t* a_ammo, std::uint32_t a_room)
{
	const std::scoped_lock lock{ mutex };
	if (!inGame || !slotsKnown || rigs.empty()) {
		return -1;
	}
	const auto loads = Rules::Loads(worn ? &SetupOf(*worn) : nullptr, guns, a_weapon, a_capacity);
	std::copy_n(loads.begin(), std::min<std::size_t>(loads.size(), a_ammo ? a_room : 0), a_ammo);
	return static_cast<std::int32_t>(loads.size());
}

extern "C" __declspec(dllexport) std::uint32_t Rig_AidItem(std::uint32_t a_pouch)
{
	const std::scoped_lock lock{ mutex };
	if (!inGame || !worn) {
		return 0;
	}
	const auto& aid = SetupOf(*worn).aid;
	return a_pouch < aid.size() ? aid[a_pouch] : 0;
}

extern "C" __declspec(dllexport) bool Rig_State(void (*a_receive)(void* a_context, const char* a_json), void* a_context)
{
	const auto player = RE::PlayerCharacter::GetSingleton();
	if (!inGame || !player || !a_receive || rigs.empty()) {
		return false;
	}
	a_receive(a_context, State(*player).c_str());
	return true;
}

extern "C" __declspec(dllexport) bool Rig_Command(const char* a_name, const char* a_text)
{
	const auto command = a_name ? std::ranges::find(COMMANDS, std::string_view{ a_name }, [](const Command& a_command) { return std::string_view{ a_command.name }; }) : COMMANDS.end();
	if (!inGame || command == COMMANDS.end()) {
		return false;
	}
	command->run(a_text, nullptr);
	return true;
}

extern "C" __declspec(dllexport) void Rig_Open()
{
	// PrismaUI gives the keys back a little after another panel closes.
	opening = 10;
}

// F4SE 0.6.23 loads a plugin only if it exports F4SEPlugin_Query as well as F4SEPlugin_Load.
F4SE_PLUGIN_QUERY(const F4SE::QueryInterface* a_f4se, F4SE::PluginInfo* a_info)
{
	a_info->infoVersion = F4SE::PluginInfo::kVersion;
	a_info->name = "Rig";
	a_info->version = 3;
	return !a_f4se->IsEditor() && a_f4se->RuntimeVersion() == F4SE::RUNTIME_1_10_163;
}

F4SE_PLUGIN_LOAD(const F4SE::LoadInterface* a_f4se)
{
	if (a_f4se->IsEditor() || a_f4se->RuntimeVersion() != F4SE::RUNTIME_1_10_163) {
		return false;
	}
	Startup::Init(a_f4se, { .trampoline = true, .trampolineSize = 128 });

	// The first two are in the function that the Pip-Boy, quick keys, container menu and inventory panel use an item with:
	// its question whether it may, and its general message when it may not. The others are the two buttons on the
	// Pip-Boy's status page. From a 1.10.163 disassembly.
	hooked = HookCall(REL::ID(332489), 0x1CF, RefusalText::Hook, RefusalText::original) &&
	         HookCall(REL::ID(332489), 0x17A, CanEquip::Hook, CanEquip::original) &&
	         HookCall(REL::ID(160867), 0x458, StatusButton<STIMPAK>::Hook, StatusButton<STIMPAK>::original) &&
	         HookCall(REL::ID(160867), 0x469, StatusButton<RADAWAY>::Hook, StatusButton<RADAWAY>::original);
	if (!hooked) {
		REX::ERROR("this Fallout4.exe is not laid out as expected, so aid is not limited");
	}

	throwHooked = HookCall(REL::ID(150410), 0xA8, ThrowKey::CanThrow, ThrowKey::canThrow);
	if (throwHooked) {
		ThrowKey::original = REL::Relocation<std::uintptr_t>{ RE::MeleeThrowHandler::VTABLE[0] }.write_vfunc(8, ThrowKey::Hook);
	} else {
		REX::ERROR("this Fallout4.exe is not laid out as expected, so grenades are not limited");
	}

	const auto save = F4SE::GetSerializationInterface();
	save->SetUniqueID('IMRG');
	save->SetSaveCallback(Save);
	save->SetLoadCallback(Load);
	save->SetRevertCallback(Revert);
	F4SE::GetMessagingInterface()->RegisterListener(OnMessage);
	return true;
}
