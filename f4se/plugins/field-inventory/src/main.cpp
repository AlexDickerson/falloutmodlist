#include "Attachments.h"
#include "Bake.h"
#include "Codex.h"
#include "FloorPlan.h"
#include "GameThread.h"
#include "Ghost.h"
#include "Jpeg.h"
#include "Json.h"
#include "Palette.h"
#include "Parts.h"
#include "PipboyData.h"
#include "Slots.h"

#include <GunSlotsAPI.h>
#include <ItemCardRowsAPI.h>
#include <ModCredits.h>
#include <RigAPI.h>
#include <Startup.h>

#include <fstream>
#include <map>
#include <set>

// The PrismaUI header brings in Windows.h. Without this its ERROR macro breaks REX::ERROR.
#define NOGDI
#include "PrismaUI_F4_API.h"

namespace
{
	constexpr const char* INI_FILE{ ".\\Data\\F4SE\\Plugins\\FieldInventory.ini" };
	// MCM's own layout: shipped defaults, then what the player changed. Works without MCM.
	constexpr const char* DEFAULTS_FILE{ ".\\Data\\MCM\\Config\\FieldInventory\\settings.ini" };
	constexpr const char* SETTINGS_FILE{ ".\\Data\\MCM\\Settings\\FieldInventory.ini" };
	constexpr const char* PAGE{ "FieldInventory/index.html" };

	PRISMA_UI_API::IVPrismaUI11*          prisma{ nullptr };
	PrismaView                            view{ 0 };
	bool                                  pageReady{ false };
	bool                                  open{ false };
	std::chrono::steady_clock::time_point closedAt{};
	std::int32_t                          openKey{ 0 };
	std::atomic_bool                      inGame{ false };

	// What a row on the page stands for. The stack may be gone, so look it up before reading it.
	struct Row
	{
		RE::TESBoundObject*                object;
		const RE::BGSInventoryItem::Stack* stack;
	};
	std::vector<Row> rows;
	std::uint32_t    listNumber{ 0 };

	const RE::TESBoundObject* lastChanged{ nullptr };  // logged once the change has settled

	ModCredits::Table credits;  // who made the mod an item comes from; filled once at the start

	// The rows Item Card Info adds to the game's cards, so that a new one shows up here as well. Null without it.
	ItemCardRows::Function extraRows{ nullptr };

	RigAPI::Open openRig{ nullptr };  // the rig screen, null without Rig.dll

	// For our own rig page, see State and Command in Rig.dll's RigAPI.h. Null with an older one, and then openRig is used.
	using RigState = bool (*)(void (*a_receive)(void* a_context, const char* a_json), void* a_context);
	using RigCommand = bool (*)(const char* a_name, const char* a_text);
	RigState   rigState{ nullptr };
	RigCommand rigCommand{ nullptr };

	std::array<std::uint8_t, 3> HudColor()
	{
		const auto part = [](const char* a_name, std::int32_t a_default) {
			const auto setting = RE::GetINISetting(a_name);
			return static_cast<std::uint8_t>(std::clamp(setting ? setting->GetInt() : a_default, 0, 255));
		};
		return { part("iHUDColorR:Interface", 18), part("iHUDColorG:Interface", 255), part("iHUDColorB:Interface", 21) };
	}

	// The table and the switch belong to Item Card Info, so one switch covers its cards and this panel.
	void LoadCredits()
	{
		std::ifstream file(ModCredits::FILE_PATH);
		const auto    data = RE::TESDataHandler::GetSingleton();
		if (!file || !data) {
			REX::WARN("{} is missing, so mod authors are not shown", ModCredits::FILE_PATH);
			return;
		}
		const auto plugins = credits.Load(file, [data](const std::string& a_plugin) -> std::optional<std::uint32_t> {
			const auto mod = data->LookupModByName(a_plugin);
			if (!mod || !mod->IsActive()) {
				return std::nullopt;
			}
			return data->LookupFormID(0, a_plugin);
		});
		REX::INFO("authors known for {} plugins of this load order", plugins);
	}

	bool ShowCredits()
	{
		const auto value = REX::W32::GetPrivateProfileIntA("Credits", "bShow", 1, ".\\Data\\MCM\\Config\\ItemCardInfo\\settings.ini");
		return REX::W32::GetPrivateProfileIntA("Credits", "bShow", static_cast<std::int32_t>(value), ".\\Data\\MCM\\Settings\\ItemCardInfo.ini") != 0;
	}

	const char* Kind(const RE::TESForm& a_form)
	{
		switch (a_form.GetFormType()) {
		case RE::ENUM_FORM_ID::kWEAP:
			return "Weapons";
		case RE::ENUM_FORM_ID::kARMO:
			return "Armor";
		case RE::ENUM_FORM_ID::kAMMO:
			return "Ammo";
		case RE::ENUM_FORM_ID::kALCH:
			return "Aid";
		default:
			return "Misc";
		}
	}

	// The game's own weapon type keywords. Attachments can change them, a stock turning a pistol into a rifle for one.
	bool HasType(const RE::TESObjectWEAP& a_weapon, const RE::TESObjectWEAP::InstanceData& a_data, RE::TESFormID a_keyword)
	{
		const RE::BGSKeywordForm* keywords = a_data.keywords ? a_data.keywords : &a_weapon;
		return keywords->HasKeywordID(a_keyword);
	}

	std::int32_t PrimaryKey(std::size_t a_slot);  // the key of a primary slot, 0 for none

	// The weapon slots. Lock them before the inventory, never after it.
	std::mutex                                          slotsLock;
	Slots::Loadout                                      loadout;
	std::atomic_bool                                    limitOn{ true };
	const RE::BGSKeyword*                               sidearmKeyword{ nullptr };
	std::unordered_set<RE::TESFormID>                   sidearmList;  // stands in for the keyword until the plugin has it
	thread_local const char*                            refusal{ nullptr };

	constexpr RE::TESFormID    SIDEARM_KEYWORD{ 0x900 };
	constexpr std::string_view SIDEARM_PLUGIN{ "WeaponBalance.esp" };
	constexpr const char*      SIDEARM_FILE{ "Data\\F4SE\\Plugins\\FieldInventory_Sidearms.txt" };

	template <class F>
	void ForEachPart(const RE::ExtraDataList* a_extra, F a_visit)
	{
		if (const auto parts = a_extra ? a_extra->GetByType<RE::BGSObjectInstanceExtra>() : nullptr) {
			for (const auto& part : parts->GetIndexData()) {
				if (!part.disabled) {
					a_visit(part.objectID);
				}
			}
		}
	}

	// Asks the parts, not the gun: the select fire plugin switches the gun's own flag back and forth.
	bool HasAutoPart(const RE::ExtraDataList* a_extra)
	{
		bool found = false;
		ForEachPart(a_extra, [&](RE::TESFormID a_id) {
			const auto form = RE::TESForm::GetFormByID(a_id);
			if (!form || !form->Is(RE::ENUM_FORM_ID::kOMOD)) {
				return;
			}
			RE::BGSMod::Container::Data data{};
			static_cast<const RE::BGSMod::Attachment::Mod*>(form)->Container::GetData(&data);
			for (std::uint32_t i = 0; data.propertyMods && i < data.propertyModCount; ++i) {
				const auto& change = data.propertyMods[i];
				found |= change.target == static_cast<std::uint32_t>(RE::BGSMod::Property::WEAPON::kAutomatic) && change.data.mm.min.i != 0;
			}
		});
		return found;
	}

	bool IsSidearm(const RE::TESObjectWEAP& a_weapon)
	{
		return sidearmKeyword ? a_weapon.HasKeyword(sidearmKeyword) : sidearmList.contains(a_weapon.GetFormID());
	}

	Slots::Kind SlotKind(const RE::TESObjectWEAP& a_weapon, const RE::TBO_InstanceData* a_instance, const RE::ExtraDataList* a_extra)
	{
		constexpr RE::TESFormID RIFLE{ 0x0004A0A1 };
		constexpr RE::TESFormID TWO_HANDED{ 0x0004A0A5 };

		const auto& data = a_instance ? *static_cast<const RE::TESObjectWEAP::InstanceData*>(a_instance) : a_weapon.weaponData;
		if (a_weapon.IsThrownWeapon()) {
			return Slots::Kind::kThrown;
		}
		if (!a_weapon.IsGunWeapon()) {
			return HasType(a_weapon, data, TWO_HANDED) ? Slots::Kind::kPrimary : Slots::Kind::kMelee;
		}
		// A full-auto receiver or a rifle stock turns a sidearm into a primary.
		const bool small = IsSidearm(a_weapon) && !HasAutoPart(a_extra) && (!HasType(a_weapon, data, RIFLE) || a_weapon.HasKeywordID(RIFLE));
		return small ? Slots::Kind::kSidearm : Slots::Kind::kPrimary;
	}

	Slots::Weapon Identify(const RE::TESBoundObject& a_object, const RE::ExtraDataList* a_extra)
	{
		Slots::Weapon out{ a_object.GetFormID(), {} };
		ForEachPart(a_extra, [&](RE::TESFormID a_id) { out.parts.push_back(a_id); });
		std::ranges::sort(out.parts);
		return out;
	}

	struct Carried
	{
		Slots::Weapon weapon;
		Slots::Kind   kind;
		bool          equipped;
	};

	std::vector<Carried> CarriedWeapons(RE::PlayerCharacter& a_player)
	{
		std::vector<Carried> out;
		if (const auto inventory = a_player.inventoryList) {
			const RE::BSAutoReadLock lock{ inventory->rwLock };
			for (const auto& item : inventory->data) {
				const auto weapon = item.object ? item.object->As<RE::TESObjectWEAP>() : nullptr;
				if (!weapon) {
					continue;
				}
				std::uint32_t stackID = 0;
				for (auto stack = item.stackData.get(); stack; stack = stack->nextStack.get(), ++stackID) {
					const auto instance = item.GetInstanceData(stackID);
					if (weapon->GetPlayable(instance)) {
						out.push_back({ Identify(*weapon, stack->extra.get()), SlotKind(*weapon, instance, stack->extra.get()), stack->IsEquipped() });
					}
				}
			}
		}
		return out;
	}

	// Empties the slots of weapons that are gone or were rebuilt, and gives what the player holds a free slot.
	// Waits until combat is over, so that a dropped gun can be picked up again. Needs slotsLock.
	void TidySlots(RE::PlayerCharacter& a_player)
	{
		if (a_player.IsInCombat()) {
			return;
		}
		const auto carried = CarriedWeapons(a_player);
		for (std::size_t i = 0; i < Slots::COUNT; ++i) {
			auto& slot = loadout.slots[i];
			if (slot && std::ranges::none_of(carried, [&](const Carried& a_item) { return a_item.weapon == *slot && a_item.kind == Slots::KINDS[i]; })) {
				REX::INFO("slot {} emptied: {:08X} is gone or was changed", i, slot->form);
				slot.reset();
			}
		}
		for (const auto& item : carried) {
			if (item.equipped && loadout.Use(item.weapon, item.kind, false) == Slots::Answer::kFull) {
				REX::INFO("{:08X} is equipped without a slot", item.weapon.form);
			}
		}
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

	// The game asks this before the Pip-Boy, a quick key, the container menu or this panel equips something.
	// An answer it doesn't know makes it show its general message, which RefusalText replaces.
	struct CanEquip
	{
		using Result = RE::ActorEquipManager::CanEquipResult;
		static constexpr auto NO_SLOT{ static_cast<Result>(100) };

		static Result Hook(RE::ActorEquipManager* a_manager, RE::Actor* a_actor, const std::uint32_t& a_handleID, std::uint32_t a_stackID)
		{
			refusal = nullptr;
			const auto result = original(a_manager, a_actor, a_handleID, a_stackID);
			const auto player = RE::PlayerCharacter::GetSingleton();
			if (result != Result::kSuccess || !limitOn || !player || a_actor != player) {
				return result;
			}
			const auto inventory = RE::BGSInventoryInterface::GetSingleton();
			const auto item = inventory ? inventory->RequestInventoryItem(a_handleID) : nullptr;
			const auto weapon = item && item->object ? item->object->As<RE::TESObjectWEAP>() : nullptr;
			const auto stack = weapon ? item->GetStackByID(a_stackID) : nullptr;
			if (!stack || stack->IsEquipped()) {
				return result;  // the same question comes before taking something off
			}

			const auto kind = SlotKind(*weapon, item->GetInstanceData(a_stackID), stack->extra.get());
			const auto id = Identify(*weapon, stack->extra.get());
			const std::scoped_lock lock{ slotsLock };
			TidySlots(*player);
			const bool combat = player->IsInCombat();
			switch (loadout.Use(id, kind, combat)) {
			case Slots::Answer::kInSlot:
				REX::INFO("equip {:08X} allowed{}: it has a slot", id.form, combat ? " in combat" : "");
				return result;
			case Slots::Answer::kCombat:
				refusal = "In combat you can only use the weapons in your slots.";
				break;
			default:
				refusal = kind == Slots::Kind::kPrimary ? "Both primary slots are taken." :
				          kind == Slots::Kind::kSidearm ? "Your sidearm slot is taken." :
				          kind == Slots::Kind::kMelee   ? "Your melee slot is taken." :
				                                          "Your throwable slot is taken.";
				break;
			}
			REX::INFO("equip {:08X} refused: {}", id.form, refusal);
			return NO_SLOT;
		}

		static inline Result (*original)(RE::ActorEquipManager*, RE::Actor*, const std::uint32_t&, std::uint32_t){ nullptr };
	};

	struct RefusalText
	{
		static void Hook(const char* a_message, const char* a_sound, bool a_throttle, bool a_warning)
		{
			const auto text = std::exchange(refusal, nullptr);
			original(text ? text : a_message, a_sound, a_throttle, a_warning);
			if (fromPanel) {
				panelRefusal = text ? text : a_message ? a_message : "";
			}
		}

		static inline void (*original)(const char*, const char*, bool, bool){ nullptr };

		// Set while the panel equips something, because the game's message is behind it. Other plugins' reasons come through here too.
		static inline bool        fromPanel{ false };
		static inline std::string panelRefusal;
	};

	// Scripts and some other mods equip weapons without the question above. This only writes them to the log.
	class EquipSink : public RE::BSTEventSink<RE::TESEquipEvent>
	{
		RE::BSEventNotifyControl ProcessEvent(const RE::TESEquipEvent& a_event, RE::BSTEventSource<RE::TESEquipEvent>*) override
		{
			if (a_event.equipped && a_event.actor && a_event.actor.get() == RE::PlayerCharacter::GetSingleton()) {
				if (const auto form = RE::TESForm::GetFormByID(a_event.baseObject); form && form->Is(RE::ENUM_FORM_ID::kWEAP)) {
					GameThread::AddTask("weapon equipped", [id = a_event.baseObject]() { Check(id); });
				}
			}
			return RE::BSEventNotifyControl::kContinue;
		}

		static void Check(std::uint32_t a_form)
		{
			const auto player = RE::PlayerCharacter::GetSingleton();
			if (!player || !limitOn) {
				return;
			}
			const auto             combat = player->IsInCombat() ? " in combat" : "";
			const auto             carried = CarriedWeapons(*player);
			const std::scoped_lock lock{ slotsLock };
			for (const auto& item : carried) {
				if (item.equipped && item.weapon.form == a_form) {
					if (const auto slot = loadout.Find(item.weapon)) {
						REX::INFO("{:08X} is now equipped{}, from slot {}", a_form, combat, *slot);
					} else {
						REX::WARN("{:08X} is now equipped{} without a slot", a_form, combat);
					}
				}
			}
		}
	};

	// Slots follow the save game.
	constexpr std::uint32_t SLOTS_RECORD{ 'SLOT' };
	constexpr std::uint32_t SLOTS_VERSION{ 1 };

	void SaveSlots(const F4SE::SerializationInterface* a_save)
	{
		const std::scoped_lock lock{ slotsLock };
		if (!a_save->OpenRecord(SLOTS_RECORD, SLOTS_VERSION)) {
			REX::ERROR("could not save the slots");
			return;
		}
		for (const auto& slot : loadout.slots) {
			a_save->WriteRecordData(slot ? slot->form : 0u);
			a_save->WriteRecordData(static_cast<std::uint32_t>(slot ? slot->parts.size() : 0));
			for (const auto part : slot ? slot->parts : std::vector<std::uint32_t>{}) {
				a_save->WriteRecordData(part);
			}
		}
	}

	void LoadSlots(const F4SE::SerializationInterface* a_save)
	{
		const std::scoped_lock lock{ slotsLock };
		const auto read = [&](std::uint32_t& a_out) { return a_save->ReadRecordData(a_out) == sizeof(a_out); };

		for (auto& slot : loadout.slots) {
			std::uint32_t form = 0, count = 0;
			if (!read(form) || !read(count) || count > 256) {
				REX::ERROR("the saved slots can't be read");
				return;
			}
			// The load order may have changed since the save. A weapon that lost a part no longer matches anyway.
			const auto    newForm = a_save->ResolveFormID(form);
			Slots::Weapon weapon{ newForm.value_or(0), {} };
			for (std::uint32_t i = 0; i < count; ++i) {
				std::uint32_t part = 0;
				if (!read(part)) {
					return;
				}
				weapon.parts.push_back(a_save->ResolveFormID(part).value_or(0));
			}
			std::ranges::sort(weapon.parts);
			if (form && weapon.form) {
				slot = std::move(weapon);
			}
		}
	}

	// Where the player has walked inside buildings, for the floor plan. Follows the save game.
	struct Footsteps
	{
		static constexpr std::uint32_t RECORD{ 'WALK' };
		static constexpr std::uint32_t VERSION{ 1 };

		static void Update(RE::PlayerCharacter& a_player, float a_delta)
		{
			waited += a_delta;
			if (!inGame || waited < 0.25F) {
				return;
			}
			waited = 0;
			const auto cell = a_player.GetParentCell();
			const auto form = cell && cell->IsInterior() ? cell->GetFormID() : 0;
			// Going through a door can change the place and the cell at different moments, so let it settle first.
			if (std::exchange(lastCell, form) == form && form) {
				const std::scoped_lock lock{ mutex };
				Explored::Walk(trails[form], FloorPlan::ToPoint(a_player.GetPosition()));
			}
		}

		static Explored::Trail Trail(RE::PlayerCharacter& a_player)
		{
			const std::scoped_lock lock{ mutex };
			const auto             cell = a_player.GetParentCell();
			const auto             found = cell ? trails.find(cell->GetFormID()) : trails.end();
			return found != trails.end() ? found->second : Explored::Trail{};
		}

		static void Clear()
		{
			const std::scoped_lock lock{ mutex };
			trails.clear();
			lastCell = 0;
		}

		static void Save(const F4SE::SerializationInterface* a_save)
		{
			const std::scoped_lock lock{ mutex };
			if (!a_save->OpenRecord(RECORD, VERSION)) {
				REX::ERROR("could not save where you have been");
				return;
			}
			a_save->WriteRecordData(static_cast<std::uint32_t>(trails.size()));
			for (const auto& [cell, trail] : trails) {
				a_save->WriteRecordData(cell);
				a_save->WriteRecordData(static_cast<std::uint32_t>(trail.size()));
				a_save->WriteRecordData(trail.data(), static_cast<std::uint32_t>(trail.size() * sizeof(Explored::Spot)));
			}
		}

		static void Load(const F4SE::SerializationInterface* a_save)
		{
			const std::scoped_lock lock{ mutex };
			const auto             read = [&](std::uint32_t& a_out) { return a_save->ReadRecordData(a_out) == sizeof(a_out); };

			std::uint32_t count = 0;
			if (!read(count)) {
				return;
			}
			for (std::uint32_t i = 0; i < count; ++i) {
				std::uint32_t cell = 0, spots = 0;
				if (!read(cell) || !read(spots) || spots > 100000) {
					REX::ERROR("the saved floor plans can't be read");
					return;
				}
				Explored::Trail trail(spots);
				const auto      size = static_cast<std::uint32_t>(spots * sizeof(Explored::Spot));
				if (a_save->ReadRecordData(trail.data(), size) != size) {
					REX::ERROR("the saved floor plans are cut off");
					return;
				}
				// The load order may have changed since the save.
				if (const auto form = a_save->ResolveFormID(cell)) {
					trails[*form] = std::move(trail);
				}
			}
			REX::INFO("loaded where you have been in {} buildings", trails.size());
		}

	private:
		static inline std::mutex       mutex;
		static inline Explored::Trails trails;
		static inline std::uint32_t    lastCell{ 0 };
		static inline float            waited{ 0 };
	};

	void SaveAll(const F4SE::SerializationInterface* a_save)
	{
		SaveSlots(a_save);
		Footsteps::Save(a_save);
		Codex::Save(a_save);
	}

	void Revert(const F4SE::SerializationInterface*)
	{
		{
			const std::scoped_lock lock{ slotsLock };
			loadout = {};
		}
		Footsteps::Clear();
		Codex::Clear();
	}

	void LoadAll(const F4SE::SerializationInterface* a_save)
	{
		Revert(a_save);
		std::uint32_t type = 0, version = 0, length = 0;
		while (a_save->GetNextRecordInfo(type, version, length)) {
			if (type == SLOTS_RECORD && version == SLOTS_VERSION) {
				LoadSlots(a_save);
			} else if (type == Footsteps::RECORD && version == Footsteps::VERSION) {
				Footsteps::Load(a_save);
			} else if (type == Codex::RECORD && version == Codex::VERSION) {
				Codex::Load(a_save);
			}
		}
	}

	void LoadSidearms()
	{
		const auto data = RE::TESDataHandler::GetSingleton();
		sidearmKeyword = data ? data->LookupForm<RE::BGSKeyword>(SIDEARM_KEYWORD, SIDEARM_PLUGIN) : nullptr;
		if (sidearmKeyword) {
			REX::INFO("sidearms are marked by the keyword in {}", SIDEARM_PLUGIN);
			return;
		}
		std::ifstream file{ SIDEARM_FILE };
		std::size_t   missing = 0;
		for (std::string line; data && std::getline(file, line);) {
			if (const auto entry = Slots::ParseLine(line)) {
				const auto weapon = data->LookupForm<RE::TESObjectWEAP>(entry->second, entry->first);
				weapon ? static_cast<void>(sidearmList.insert(weapon->GetFormID())) : static_cast<void>(++missing);
			}
		}
		REX::INFO("{} sidearms from the list, {} of its guns are not in the game", sidearmList.size(), missing);
	}

	RE::TESModel* BaseModel(RE::TESBoundObject& a_object, RE::PlayerCharacter& a_player)
	{
		RE::TESModel* model = nullptr;
		if (const auto weapon = a_object.As<RE::TESObjectWEAP>()) {
			model = weapon;
		} else if (const auto ammo = a_object.As<RE::TESAmmo>()) {
			model = ammo;
		} else if (const auto armor = a_object.As<RE::TESObjectARMO>()) {
			model = &armor->worldModel[a_player.GetSex() == RE::SEX::kFemale ? 1 : 0];
			if (!model->GetModel() || !*model->GetModel()) {
				model = &armor->worldModel[0];
			}
		} else if (const auto aid = a_object.As<RE::AlchemyItem>()) {
			model = aid;
		} else if (const auto ingredient = a_object.As<RE::IngredientItem>()) {
			model = ingredient;
		} else if (const auto note = a_object.As<RE::BGSNote>()) {
			model = note;
		} else if (const auto book = a_object.As<RE::TESObjectBOOK>()) {
			model = book;
		} else if (const auto key = a_object.As<RE::TESKey>()) {
			model = key;
		} else if (const auto misc = a_object.As<RE::TESObjectMISC>()) {
			model = misc;
		}
		return model;
	}

	// The game shows an item with other materials than its models name if its records say so: paint on a gun, or the
	// sights of the barrel that's on it. "swaps" has the form IDs of those records, and a later one wins.
	void AppendParts(std::string& a_json, RE::TESBoundObject& a_object, const RE::TBO_InstanceData* a_instance, const RE::ExtraDataList* a_extra, RE::PlayerCharacter& a_player)
	{
		std::string names;
		std::string models;
		std::string swaps;
		const auto  add = [](std::string& a_list, const char* a_text) {
			if (a_text && *a_text) {
				a_list += (a_list.empty() ? "" : ",") + JsonText(a_text);
			}
		};

		const auto addSwap = [&swaps](const RE::BGSMaterialSwap* a_swap) {
			if (a_swap) {
				swaps += std::format("{}{:08X}", swaps.empty() ? "" : ",", a_swap->GetFormID());
			}
		};
		const auto addModel = [&](RE::TESModel* a_model) {
			if (a_model) {
				add(models, a_model->GetModel());
				const auto own = a_model->GetAsModelMaterialSwap();
				addSwap(own ? own->swapForm : nullptr);
			}
		};

		addModel(BaseModel(a_object, a_player));
		if (const auto parts = a_extra ? a_extra->GetByType<RE::BGSObjectInstanceExtra>() : nullptr) {
			for (const auto& part : parts->GetIndexData()) {
				const auto form = part.disabled ? nullptr : RE::TESForm::GetFormByID(part.objectID);
				if (form && form->Is(RE::ENUM_FORM_ID::kOMOD)) {
					const auto mod = static_cast<RE::BGSMod::Attachment::Mod*>(form);
					add(names, mod->GetFullName());
					addModel(mod);
				}
			}
		}
		if (const auto all = a_instance ? a_instance->GetMaterialSwapArray() : nullptr) {
			for (const auto swap : *all) {
				addSwap(swap);
			}
		}
		a_json += std::format(",\"parts\":[{}],\"models\":[{}],\"swaps\":\"{}\"", names, models, swaps);
	}

	// Damage or armor against one kind of damage, named like the game's cards: poison and radiation don't follow our
	// armor rule, so they stay a resistance.
	std::string TypeLabel(const RE::TESForm* a_type, bool a_armor)
	{
		const auto type = a_type ? a_type->As<RE::BGSDamageType>() : nullptr;
		const auto stats = RE::ActorValue::GetSingleton();
		const auto against = type ? type->data.resistance : nullptr;
		if (!against || !stats) {
			return a_armor ? "Other armor" : "Other damage";
		}
		const char* name = against == stats->energyResistance      ? "Energy" :
		                   against == stats->electricalResistance  ? "Electric" :
		                   against == stats->fireResistance        ? "Fire" :
		                   against == stats->frostResistance       ? "Cold" :
		                   against == stats->poisonResistance      ? "Poison" :
		                   against == stats->radExposureResistance ? "Radiation" :
		                                                             nullptr;
		if (!name) {
			const auto own = RE::TESFullName::GetFullName(*against);
			return own.empty() ? (a_armor ? "Other armor" : "Other damage") : std::string{ own };
		}
		const bool resistance = against == stats->poisonResistance || against == stats->radExposureResistance;
		return std::format("{} {}", name, !a_armor ? "damage" : resistance ? "Resistance" : "Threshold");
	}

	void AppendRow(std::string& a_rows, std::string_view a_label, std::string_view a_value)
	{
		a_rows += std::format("{}[{},{}]", a_rows.empty() ? "" : ",", JsonText(a_label), JsonText(a_value));
	}

	// Damage types of a weapon or armor, one row each.
	template <class T>
	std::string TypeRows(const T* a_types, bool a_armor)
	{
		std::string rows;
		if (a_types) {
			for (const auto& entry : *a_types) {
				if (entry.second.i != 0) {
					AppendRow(rows, TypeLabel(entry.first, a_armor), std::format("{}", entry.second.i));
				}
			}
		}
		return rows;
	}

	std::string ExtraRows(const RE::TESBoundObject& a_object, const RE::TBO_InstanceData* a_instance)
	{
		std::string rows;
		if (extraRows) {
			extraRows(&a_object, a_instance, [](void* a_rows, const char* a_label, const char* a_value) {
				// Electric damage and armor already have a row of their own here, see TypeRows.
				if (!std::string_view{ a_label }.starts_with("Electric ")) {
					AppendRow(*static_cast<std::string*>(a_rows), a_label, a_value);
				}
			}, &rows);
		}
		return rows;
	}

	void AppendStats(std::string& a_json, const RE::TESBoundObject& a_object, const RE::TBO_InstanceData* a_instance)
	{
		if (const auto weapon = a_object.As<RE::TESObjectWEAP>()) {
			const auto& data = a_instance ? *static_cast<const RE::TESObjectWEAP::InstanceData*>(a_instance) : weapon->weaponData;
			// In this modlist most guns do 0 and the round carries the damage. The game adds the two.
			const float damage = data.attackDamage + (data.ammo ? data.ammo->data.damage : 0.0f);
			a_json += std::format(",\"damage\":{:.1f},\"typed\":[{}],\"range\":{:.0f},\"magazine\":{},\"thrown\":{},\"gun\":{},\"pistol\":{},\"heavy\":{},\"ammo\":{}",
				damage, TypeRows(data.damageTypes, false), data.maxRange, data.ammoCapacity, weapon->IsThrownWeapon(), weapon->IsGunWeapon(),
				HasType(*weapon, data, 0x0004A0A0), HasType(*weapon, data, 0x0004A0A3),
				JsonText(data.ammo ? RE::TESFullName::GetFullName(*data.ammo) : std::string_view{}));
		} else if (const auto armor = a_object.As<RE::TESObjectARMO>()) {
			const auto& data = a_instance ? *static_cast<const RE::TESObjectARMO::InstanceData*>(a_instance) : armor->armorData;
			a_json += std::format(",\"armor\":{},\"typed\":[{}],\"slots\":{}", data.rating, TypeRows(data.damageTypes, true), armor->bipedModelData.bipedObjectSlots);
		}
	}

	// What a chem, food or drink does to the player, by its form: the effects that would work on them now. Many aid
	// items list one effect for each perk rank, and conditions pick between those.
	std::string AidEffects(RE::PlayerCharacter& a_player)
	{
		using Flag = RE::EffectSetting::EffectSettingData::Flag;
		std::string                         out;
		std::set<const RE::TESBoundObject*> seen;
		for (const auto& row : rows) {
			const auto aid = row.object->As<RE::AlchemyItem>();
			if (!aid || !seen.insert(aid).second) {
				continue;
			}
			std::string effects;
			for (const auto effect : aid->listOfEffects) {
				const auto setting = effect ? effect->effectSetting : nullptr;
				if (!setting || setting->data.flags.any(Flag::kHideInUI) ||
					!effect->conditions.IsTrue(&a_player, &a_player) || !setting->conditions.IsTrue(&a_player, &a_player)) {
					continue;
				}
				const auto name = RE::TESFullName::GetFullName(*setting);
				if (name.empty()) {
					continue;
				}
				effects += std::format("{}{{\"name\":{},\"size\":{},\"seconds\":{}}}", effects.empty() ? "" : ",", JsonText(name),
					setting->data.flags.any(Flag::kNoMagnitude) ? 0.0f : effect->data.magnitude,
					setting->data.flags.any(Flag::kNoDuration) ? 0 : effect->data.duration);
			}
			out += std::format("{}\"{:08X}\":[{}]", out.empty() ? "" : ",", aid->GetFormID(), effects);
		}
		return out;
	}

	// Writes every playable stack the player carries, and remembers which row is which.
	// Where the player is, for the top of the page: a building's own name, or else the location's.
	std::string PlaceName(const RE::PlayerCharacter& a_player)
	{
		const auto cell = a_player.GetParentCell();
		const auto location = a_player.currentLocation;
		const auto name = location && !(cell && cell->IsInterior()) ? location->GetFullName() : nullptr;
		return name && *name ? std::string{ name } : cell ? FloorPlan::CellName(*cell) : std::string{};
	}

	std::string BuildList(RE::PlayerCharacter& a_player)
	{
		rows.clear();
		++listNumber;

		const std::scoped_lock                  slotLock{ slotsLock };
		std::array<std::int32_t, Slots::COUNT> slotRows;
		slotRows.fill(-1);
		TidySlots(a_player);

		const bool  showCredits = ShowCredits();
		std::string items;
		if (const auto inventory = a_player.inventoryList) {
			const RE::BSAutoReadLock lock{ inventory->rwLock };
			for (auto& item : inventory->data) {
				if (!item.object) {
					continue;
				}
				std::uint32_t stackID = 0;
				for (auto stack = item.stackData.get(); stack; stack = stack->nextStack.get(), ++stackID) {
					const auto instance = item.GetInstanceData(stackID);
					const auto name = item.GetDisplayFullName(stackID);
					if (!name || !*name || !item.object->GetPlayable(instance)) {
						continue;
					}
					items += std::format("{}{{\"name\":{},\"id\":\"{:08X}\",\"kind\":\"{}\",\"count\":{},\"weight\":{},\"value\":{},\"equipped\":{},\"quest\":{}",
						items.empty() ? "" : ",", JsonText(name), item.object->GetFormID(), Kind(*item.object), stack->GetCount(),
						RE::TESWeightForm::GetFormWeight(item.object, instance), item.GetInventoryValue(stackID, true), stack->IsEquipped(), item.IsQuestObject(stackID));
					if (const auto credit = showCredits ? credits.Find(item.object->GetFormID()) : nullptr) {
						items += std::format(",\"mod\":{},\"author\":{}", JsonText(credit->mod), JsonText(credit->author));
					}
					AppendStats(items, *item.object, instance);
					items += std::format(",\"extra\":[{}]", ExtraRows(*item.object, instance));
					AppendParts(items, *item.object, instance, stack->extra.get(), a_player);
					if (const auto weapon = item.object->As<RE::TESObjectWEAP>()) {
						items += std::format(",\"fits\":{}", std::to_underlying(SlotKind(*weapon, instance, stack->extra.get())));
						if (const auto slot = loadout.Find(Identify(*weapon, stack->extra.get())); slot && (slotRows[*slot] < 0 || stack->IsEquipped())) {
							slotRows[*slot] = static_cast<std::int32_t>(rows.size());
						}
					}
					items += '}';
					rows.push_back({ item.object, stack });
				}
			}
		}

		const auto calendar = RE::Calendar::GetSingleton();
		const auto hour = calendar && calendar->gameHour ? calendar->gameHour->GetValue() : 0.0F;
		const auto color = HudColor();
		return std::format("{{\"list\":{},\"place\":{},\"hour\":{:.3f},\"color\":[{},{},{}],\"weight\":{},\"capacity\":{},\"caps\":{},\"limit\":{},\"rig\":{},\"rigPage\":{},\"combat\":{},\"slotKeys\":[{},{}],\"slots\":[{},{},{},{},{}],\"effects\":{{{}}},\"items\":[{}]}}",
			listNumber, JsonText(PlaceName(a_player)), hour, color[0], color[1], color[2],
			a_player.GetWeightInContainer(), a_player.GetMaxCarryWeight(), a_player.GetGoldAmount(),
			limitOn.load(), openRig != nullptr, rigState && rigCommand, a_player.IsInCombat(), PrimaryKey(0), PrimaryKey(1), slotRows[0], slotRows[1], slotRows[2], slotRows[3], slotRows[4], AidEffects(a_player), items);
	}

	// The attachments of one stack, for the log: they tell two copies of a gun apart.
	std::string PartIDs(const RE::BGSInventoryItem::Stack& a_stack)
	{
		std::string out;
		if (const auto parts = a_stack.extra ? a_stack.extra->GetByType<RE::BGSObjectInstanceExtra>() : nullptr) {
			for (const auto& part : parts->GetIndexData()) {
				out += std::format("{}{:08X}", out.empty() ? "" : " ", part.objectID);
			}
		}
		return out.empty() ? "none" : out;
	}

	// Logs every copy of an item, so that the log shows which one the game equipped.
	void LogCopies(RE::PlayerCharacter& a_player, const RE::TESBoundObject* a_object)
	{
		if (!a_object || !a_player.inventoryList) {
			return;
		}
		const RE::BSAutoReadLock lock{ a_player.inventoryList->rwLock };
		for (const auto& item : a_player.inventoryList->data) {
			if (item.object != a_object) {
				continue;
			}
			std::uint32_t stackID = 0;
			for (auto stack = item.stackData.get(); stack; stack = stack->nextStack.get(), ++stackID) {
				REX::INFO("  {:08X} stack {}: {} carried, {}, parts {}", a_object->GetFormID(), stackID, stack->GetCount(),
					stack->IsEquipped() ? "EQUIPPED" : "not equipped", PartIDs(*stack));
			}
		}
	}

	void SendList()
	{
		const auto player = RE::PlayerCharacter::GetSingleton();
		if (!player || !prisma->IsValid(view)) {
			return;
		}
		const auto start = std::chrono::steady_clock::now();
		const auto json = BuildList(*player);
		prisma->InteropCall(view, "showList", json.c_str());
		REX::INFO("sent list {}: {} rows, {} bytes, {} ms", listNumber, rows.size(), json.size(),
			std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now() - start).count());
	}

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

	// What the Pip-Boy and the quick keys call: equips one stack, or takes it off if it is on. It checks
	// that the item can be worn, explains on screen when it can't, and picks the slot.
	bool ToggleEquip(RE::Actor& a_actor, const ItemHandle& a_item, std::uint32_t a_stackID)
	{
		using func_t = bool (*)(RE::ActorEquipManager*, RE::Actor*, const std::uint32_t*, std::uint32_t, const RE::BGSEquipSlot*, bool, bool);
		static const REL::Relocation<func_t> func{ REL::ID(332489) };
		const auto                           manager = RE::ActorEquipManager::GetSingleton();
		return manager && func(manager, &a_actor, a_item.get(), a_stackID, nullptr, true, false);
	}

	// What the Pip-Boy calls to drop part of a stack. It keeps quest items and keys, and says so on screen.
	void DropStack(const ItemHandle& a_item, std::uint32_t a_stackID, std::uint32_t a_count)
	{
		using func_t = void (*)(std::uint32_t, const RE::BSTArray<std::uint32_t>*, std::uint32_t);
		static const REL::Relocation<func_t> func{ REL::ID(311743) };
		RE::BSTArray<std::uint32_t>          stacks;
		stacks.push_back(a_stackID);
		func(*a_item.get(), &stacks, a_count);
	}

	// Where a row's stack is now, as the index of its item and its place in that item's stacks.
	std::optional<std::pair<std::uint32_t, std::uint32_t>> FindStack(RE::BGSInventoryList& a_inventory, const Row& a_row)
	{
		const RE::BSAutoReadLock lock{ a_inventory.rwLock };
		for (std::uint32_t index = 0; index < a_inventory.data.size(); ++index) {
			const auto& item = a_inventory.data[index];
			if (item.object != a_row.object) {
				continue;
			}
			std::uint32_t stackID = 0;
			for (auto stack = item.stackData.get(); stack; stack = stack->nextStack.get(), ++stackID) {
				if (stack == a_row.stack) {
					return std::pair{ index, stackID };
				}
			}
		}
		return std::nullopt;
	}

	// The row the page means, or null after sending it a new list, because the one it had is out of date.
	const Row* RequestedRow(const RowRequest& a_request)
	{
		if (a_request.list == listNumber && a_request.row < rows.size()) {
			return &rows[a_request.row];
		}
		REX::WARN("refused: row {} of list {}, but the current list is {}", a_request.row, a_request.list, listNumber);
		SendList();
		return nullptr;
	}

	// The stack of a row that was just found, so it is still there.
	Slots::Kind RowKind(RE::BGSInventoryList& a_inventory, std::pair<std::uint32_t, std::uint32_t> a_found)
	{
		const RE::BSAutoReadLock lock{ a_inventory.rwLock };
		const auto&              item = a_inventory.data[a_found.first];
		const auto               stack = item.GetStackByID(a_found.second);
		return SlotKind(*item.object->As<RE::TESObjectWEAP>(), item.GetInstanceData(a_found.second), stack->extra.get());
	}

	std::optional<Slots::Weapon> WeaponInHand(RE::PlayerCharacter& a_player)
	{
		for (auto& item : CarriedWeapons(a_player)) {
			if (item.equipped && item.kind != Slots::Kind::kThrown) {
				return std::move(item.weapon);
			}
		}
		return std::nullopt;
	}

	// The game swaps out clashing armor by looking at the body it shows, which isn't rebuilt while the panel has the
	// game paused. From the second change on, outfits would pile up. So go by what the inventory says is worn.
	void TakeOffClashing(RE::PlayerCharacter& a_player, const Row& a_row)
	{
		const auto armor = a_row.object->As<RE::TESObjectARMO>();
		if (!armor || a_row.stack->IsEquipped() || RE::PowerArmor::ActorInPowerArmor(a_player)) {
			return;  // taking something off never clashes, and power armor refuses the change anyway
		}
		std::vector<Row> clashing;
		{
			const RE::BSAutoReadLock lock{ a_player.inventoryList->rwLock };
			for (const auto& item : a_player.inventoryList->data) {
				const auto other = item.object ? item.object->As<RE::TESObjectARMO>() : nullptr;
				if (!other || (other->bipedModelData.bipedObjectSlots & armor->bipedModelData.bipedObjectSlots) == 0) {
					continue;
				}
				std::uint32_t stackID = 0;
				for (auto stack = item.stackData.get(); stack; stack = stack->nextStack.get(), ++stackID) {
					if (stack->IsEquipped() && other->GetPlayable(item.GetInstanceData(stackID))) {
						clashing.push_back({ item.object, stack });
					}
				}
			}
		}
		for (const auto& row : clashing) {
			if (const auto found = FindStack(*a_player.inventoryList, row)) {
				const ItemHandle handle{ a_player, found->first };
				const bool       done = ToggleEquip(a_player, handle, found->second);
				REX::INFO("take off {:08X} for {:08X}: {}", row.object->GetFormID(), a_row.object->GetFormID(), done ? "accepted" : "refused by the game");
			}
		}
	}

	// Taking off a copy can merge its stack with this one. Any copy with the same parts will do then.
	std::optional<std::pair<std::uint32_t, std::uint32_t>> FindCopy(RE::BGSInventoryList& a_inventory, const RE::TESBoundObject* a_object, const std::string& a_parts)
	{
		const RE::BSAutoReadLock lock{ a_inventory.rwLock };
		for (std::uint32_t index = 0; index < a_inventory.data.size(); ++index) {
			const auto& item = a_inventory.data[index];
			if (item.object != a_object) {
				continue;
			}
			std::uint32_t stackID = 0;
			for (auto stack = item.stackData.get(); stack; stack = stack->nextStack.get(), ++stackID) {
				if (!stack->IsEquipped() && PartIDs(*stack) == a_parts) {
					return std::pair{ index, stackID };
				}
			}
		}
		return std::nullopt;
	}

	void OnEquip(const char* a_text, void*)
	{
		const auto player = RE::PlayerCharacter::GetSingleton();
		RowRequest request;
		if (!open || !player || !player->inventoryList || !a_text || !ParseRow(a_text, request)) {
			return;
		}
		const auto wanted = RequestedRow(request);
		if (!wanted || !wanted->object->Is(RE::ENUM_FORM_ID::kWEAP, RE::ENUM_FORM_ID::kARMO, RE::ENUM_FORM_ID::kALCH)) {
			return;  // notes and holotapes need the Pip-Boy
		}
		const auto row = *wanted;
		if (auto found = FindStack(*player->inventoryList, row)) {
			const auto parts = PartIDs(*row.stack);  // still there: it was just found
			TakeOffClashing(*player, row);
			found = FindStack(*player->inventoryList, row);
			if (!found) {
				found = FindCopy(*player->inventoryList, row.object, parts);
			}
			if (!found) {
				REX::WARN("equip {:08X}: that stack was lost while making room", row.object->GetFormID());
				SendList();
				return;
			}
			// Here the player sees the slots, so a full one makes room. The Pip-Boy and quick keys refuse instead.
			if (limitOn && row.object->IsWeapon() && !row.stack->IsEquipped() && !player->IsInCombat()) {
				const auto             kind = RowKind(*player->inventoryList, *found);
				const auto             held = WeaponInHand(*player);
				const std::scoped_lock lock{ slotsLock };
				loadout.Replace(Identify(*row.object, row.stack->extra.get()), kind, held);
			}
			const ItemHandle handle{ *player, found->first };
			RefusalText::panelRefusal.clear();
			RefusalText::fromPanel = true;
			const bool done = ToggleEquip(*player, handle, found->second);
			RefusalText::fromPanel = false;
			if (!RefusalText::panelRefusal.empty()) {
				prisma->InteropCall(view, "showRefusal", RefusalText::panelRefusal.c_str());
			}
			REX::INFO("equip {:08X}, stack {}, parts {}: {}", row.object->GetFormID(), found->second, parts, done ? "accepted" : "refused by the game");
			lastChanged = row.object;
		} else {
			REX::WARN("equip {:08X}: that stack is no longer in the inventory", row.object->GetFormID());
		}
		SendList();
	}

	// "list row count" drops that many of a stack at the player's feet.
	void OnDrop(const char* a_text, void*)
	{
		const auto    player = RE::PlayerCharacter::GetSingleton();
		RowRequest    request;
		std::uint32_t count = 0;
		if (!open || !player || !player->inventoryList || !a_text || !ParseRowCount(a_text, request, count)) {
			return;
		}
		const auto wanted = RequestedRow(request);
		if (!wanted) {
			return;
		}
		const auto row = *wanted;
		if (const auto found = FindStack(*player->inventoryList, row)) {
			const auto carried = row.stack->GetCount();  // still there: it was just found
			count = std::min(count, carried);
			{
				const ItemHandle handle{ *player, found->first };
				DropStack(handle, found->second, count);
			}
			REX::INFO("drop {} of {} {:08X}, stack {}", count, carried, row.object->GetFormID(), found->second);
			lastChanged = row.object;
		} else {
			REX::WARN("drop {:08X}: that stack is no longer in the inventory", row.object->GetFormID());
		}
		SendList();
	}

	// The list, and right after it the attachments of one gun in that list. The page goes back to the list if the gun is gone.
	void SendAttachments(RE::PlayerCharacter& a_player, const RE::TESBoundObject* a_gun, const RE::BGSInventoryItem::Stack* a_stack, const std::vector<std::uint32_t>* a_parts)
	{
		SendList();
		auto row = std::ranges::find_if(rows, [&](const Row& a_row) { return a_row.object == a_gun && a_row.stack == a_stack; });
		if (a_parts) {
			// Changed guns are known by their parts. If there are equal ones, the one in hand is meant.
			const auto same = [&](const Row& a_row) { return a_row.object == a_gun && Attachments::SortedParts(a_row.stack->extra.get()) == *a_parts; };
			row = std::ranges::find_if(rows, [&](const Row& a_row) { return same(a_row) && a_row.stack->IsEquipped(); });
			if (row == rows.end()) {
				row = std::ranges::find_if(rows, same);
			}
		}
		std::string json{ "{}" };
		if (const auto gun = row != rows.end() ? row->object->As<RE::TESObjectWEAP>() : nullptr; gun && gun->IsGunWeapon()) {
			json = std::format("{{\"list\":{},\"row\":{},\"combat\":{},\"points\":[{}]}}", listNumber, row - rows.begin(), a_player.IsInCombat(),
				Attachments::Describe(a_player, *gun, *row->stack));
		}
		REX::INFO("attachments: {}", json);
		prisma->InteropCall(view, "showAttachments", json.c_str());
	}

	void OnAttach(const char* a_text, void*)
	{
		const auto player = RE::PlayerCharacter::GetSingleton();
		RowRequest request;
		if (!open || !player || !player->inventoryList || !a_text || !ParseRow(a_text, request)) {
			return;
		}
		if (const auto wanted = RequestedRow(request)) {
			const auto row = *wanted;
			SendAttachments(*player, row.object, row.stack, nullptr);
		}
	}

	// "list row point part" puts a carried part on a gun. Part 0 takes off what is there.
	void OnFit(const char* a_text, void*)
	{
		GameThread::Check("attachment swap");
		const auto                   player = RE::PlayerCharacter::GetSingleton();
		std::array<std::uint32_t, 4> asked{};
		if (!open || !player || !player->inventoryList || !a_text || !ParseNumbers(a_text, asked)) {
			return;
		}
		const auto wanted = RequestedRow({ asked[0], asked[1] });
		const auto gun = wanted ? wanted->object->As<RE::TESObjectWEAP>() : nullptr;
		if (!gun || !gun->IsGunWeapon()) {
			return;
		}
		const auto row = *wanted;
		if (!FindStack(*player->inventoryList, row)) {
			REX::WARN("fit on {:08X}: that stack is no longer in the inventory", gun->GetFormID());
			SendAttachments(*player, nullptr, nullptr, nullptr);
			return;
		}
		const auto before = Identify(*gun, row.stack->extra.get());
		const auto result = Attachments::Fit(*player, *gun, *row.stack, asked[2], asked[3]);
		if (result.parts) {
			// The slot goes with the gun: to the slots a gun with other parts would be another one.
			const std::scoped_lock lock{ slotsLock };
			if (const auto slot = loadout.Find(before)) {
				loadout.slots[*slot] = Slots::Weapon{ gun->GetFormID(), *result.parts };
			}
		}
		if (!result.refusal.empty()) {
			REX::INFO("fit refused: {}", result.refusal);
			prisma->InteropCall(view, "showRefusal", result.refusal.c_str());
		}
		lastChanged = gun;
		SendAttachments(*player, gun, nullptr, result.parts ? &*result.parts : &before.parts);
	}

	// Writes a part of the Pip-Boy's data next to the log, once in a session, to see what the game puts in it.
	void KeepSample(const char* a_name, const std::string& a_json)
	{
		static std::set<std::string> kept;
		if (a_json == "null" || !kept.insert(a_name).second) {
			return;
		}
		if (const auto folder = Startup::LogFolder()) {
			std::ofstream{ *folder / std::format("FieldInventory-{}.json", a_name) } << a_json;
		}
	}

	// The page opened a tab, or wants its data again.
	void OnTab(const char* a_text, void*)
	{
		const auto manager = RE::PipboyDataManager::GetSingleton();
		if (!open || !manager || !a_text) {
			return;
		}
		const std::string_view tab{ a_text };
		std::string            data;
		const auto             add = [&data, manager](const char* a_name, RE::PipboyDataGroup& a_group) {
			const auto json = PipboyData::Group(a_group);
			KeepSample(a_name, json);
			data += std::format(",\"{}\":{}", a_name, json);
		};
		if (tab == "status") {
			add("player", manager->playerInfoData);
			add("special", manager->specialData);
			add("stats", manager->statsData);
		} else if (tab == "quests") {
			add("quests", manager->questData);
		} else if (tab == "workshops") {
			add("workshops", manager->workshopData);
		} else if (tab == "statistics") {
			add("statistics", manager->logData);
		} else if (tab == "radio") {
			add("radio", manager->radioData);
		} else if (tab == "map") {
			add("map", manager->mapData);
			if (const auto player = RE::PlayerCharacter::GetSingleton()) {
				const auto plan = FloorPlan::Read(*player, Footsteps::Trail(*player));
				KeepSample("plan", plan);
				data += std::format(",\"plan\":{}", plan);
			}
		} else {
			return;
		}
		prisma->InteropCall(view, "showTab", std::format("{{\"tab\":\"{}\"{}}}", tab, data).c_str());
		REX::INFO("sent tab {}: {} bytes", tab, data.size());
	}

	std::string GamePath(std::string_view a_folder, std::string a_path);
	std::vector<std::uint8_t> ReadGameFile(const std::string& a_path);
	void        Close();

	// Runs one of the commands that the game has for the phone app, right here. They differ in their last members.
	template <class T>
	void RunCommand(REL::ID a_vtable, const T& a_values)
	{
		struct Command
		{
			std::uintptr_t vtable;
			std::uint64_t  commandID{ 0 };
			std::uint64_t  results[3]{};
			T              values;
		};
		static_assert(offsetof(Command, values) == 0x28);
		Command command{ .vtable = REL::Relocation<std::uintptr_t>{ a_vtable }.address(), .values = a_values };
		using Execute = void* (*)(Command*);
		if (const auto result = reinterpret_cast<Execute*>(command.vtable)[3](&command)) {
			RE::MemoryManager::GetSingleton().Deallocate(result, false);
		}
	}

	// "form instance type", as the quest list has them. What the Pip-Boy does when a quest is clicked: follow it or stop.
	void OnQuest(const char* a_text, void*)
	{
		std::array<std::uint32_t, 3> quest;
		if (!open || !a_text || !ParseNumbers(a_text, quest)) {
			return;
		}
		using func_t = void (*)(std::uint32_t, std::uint32_t, std::uint32_t);
		static const REL::Relocation<func_t> func{ REL::ID(306798) };
		func(quest[0], quest[1], quest[2]);
		REX::INFO("quest {:08X} followed or not", quest[0]);
	}

	// The frequency in hundredths. Runs the phone app's command, which switches the station on, or the radio off.
	void OnRadio(const char* a_text, void*)
	{
		std::array<std::uint32_t, 1> frequency;
		const auto                   manager = RE::PipboyDataManager::GetSingleton();
		if (!open || !manager || !a_text || !ParseNumbers(a_text, frequency)) {
			return;
		}
		auto& radio = manager->radioData;
		radio.LockDataGroup();
		const auto          station = PipboyData::Station(radio, static_cast<float>(frequency[0]) / 100.0f);
		const std::uint32_t id = station ? station->m_id : 0;
		radio.UnlockDataGroup();
		if (!station) {
			REX::WARN("no radio station at {}", frequency[0]);
			return;
		}
		RunCommand(RE::VTABLE::ToggleRadioStationCommand[0], id);
		REX::INFO("radio station {} switched", frequency[0]);
	}

	// The map's picture, in the HUD's color. The page asks once for each world.
	// The rig page wants its data. An empty text says that there is none.
	void OnRigState(const char*, void*)
	{
		if (!open || !rigState) {
			return;
		}
		std::string json;
		rigState([](void* a_context, const char* a_json) { *static_cast<std::string*>(a_context) = a_json; }, &json);
		prisma->InteropCall(view, "showRigState", json.c_str());
		REX::INFO("sent rig: {} bytes", json.size());
	}

	// "name text": a change to the rig. Rig.dll has the rules and leaves out what isn't possible.
	void OnRigDo(const char* a_text, void*)
	{
		GameThread::Check("rig change");
		if (!open || !rigCommand || !a_text) {
			return;
		}
		const std::string change{ a_text };
		const auto        space = change.find(' ');
		if (space != change.npos) {
			const bool known = rigCommand(change.substr(0, space).c_str(), change.substr(space + 1).c_str());
			REX::INFO("rig change {}: {}", change, known ? "sent" : "unknown");
		}
		OnRigState(nullptr, nullptr);
	}

	// The page wants one of the game's interface files, to show the drawings in it. It reads the file itself (swf.js).
	void OnArt(const char* a_text, void*)
	{
		if (!open || !a_text || !std::string_view{ a_text }.ends_with(".swf")) {
			return;
		}
		const auto file = ReadGameFile(GamePath("interface\\", a_text));
		// Without the file the page leaves the drawing out.
		prisma->InteropCall(view, "showArt", std::format("{{\"name\":{},\"file\":\"{}\"}}", JsonText(a_text), Base64(file.data(), file.size())).c_str());
		REX::INFO("drawing {}: {} bytes", a_text, file.size());
	}

	// The page wants a faint picture of a model for an empty place: its name, "side", "front" or "top", how large, and then one
	// or more sets of model files. The first set that is installed is drawn.
	void OnGhost(const char* a_text, void*)
	{
		if (!open || !a_text) {
			return;
		}
		const auto               start = std::chrono::steady_clock::now();
		std::vector<std::string> fields;
		for (const auto field : std::views::split(std::string_view{ a_text }, '>')) {
			fields.emplace_back(field.begin(), field.end());
		}
		if (fields.size() < 4) {
			return;
		}
		const auto    size = static_cast<std::uint32_t>(std::clamp(std::atoi(fields[2].c_str()), 16, 1024));
		Ghost::Mask   mask;
		std::string   used;
		for (std::size_t i = 3; i < fields.size() && mask.strength.empty(); ++i) {
			std::vector<std::vector<std::uint8_t>> files;
			for (const auto file : std::views::split(fields[i], '|')) {
				files.push_back(ReadGameFile(GamePath("meshes\\", std::string(file.begin(), file.end()))));
				if (files.back().empty()) {
					break;
				}
			}
			mask = Ghost::Draw(files, fields[1] == "side" ? Ghost::View::kSide : fields[1] == "top" ? Ghost::View::kTop : Ghost::View::kFront, size, size);
			used = fields[i];
		}
		// Without a picture the page keeps its own drawing.
		prisma->InteropCall(view, "showGhost", std::format("{{\"name\":{},\"width\":{},\"height\":{},\"mask\":\"{}\"}}", JsonText(fields[0]), mask.width, mask.height, Base64(mask.strength.data(), mask.strength.size())).c_str());
		REX::INFO("ghost {}: {} x {}, {} ms, {}", fields[0], mask.width, mask.height,
			std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now() - start).count(), mask.strength.empty() ? "no model found" : used);
	}

	void OnMapPicture(const char* a_text, void*)
	{
		if (!open || !a_text) {
			return;
		}
		const std::string name{ a_text };
		const auto        start = std::chrono::steady_clock::now();
		const auto        picture = ReadPicture(GamePath("textures\\", name), 4096);
		const auto        color = HudColor();
		const auto        file = picture ? WriteJpeg(*picture, color[0], color[1], color[2]) : std::vector<std::uint8_t>{};
		// Without a picture the page shows the places on an empty map.
		prisma->InteropCall(view, "showMapPicture", std::format("{{\"name\":{},\"picture\":\"{}\"}}", JsonText(name), Base64(file.data(), file.size())).c_str());
		REX::INFO("map picture {}: {} bytes, {} ms", name, file.size(), std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now() - start).count());
	}

	// Form ID of a place's marker. The same questions the Pip-Boy asks first, then the phone app's command.
	void OnTravel(const char* a_text, void*)
	{
		std::array<std::uint32_t, 1> marker;
		const auto                   player = RE::PlayerCharacter::GetSingleton();
		if (!open || !player || !a_text || !ParseNumbers(a_text, marker)) {
			return;
		}
		const auto manager = RE::PipboyDataManager::GetSingleton();
		const auto place = manager ? PipboyData::Place(manager->mapData, marker[0]) : std::nullopt;
		if (!place) {
			REX::WARN("no travel to {:08X}: not among the map's places", marker[0]);
			prisma->InteropCall(view, "showNote", "The game doesn't know this place.");
			return;
		}
		RE::BSString reason;
		if (!player->CanFastTravel(*place, reason)) {
			const auto text = reason.c_str();
			REX::INFO("no travel to {:08X}: {}", marker[0], text ? text : "");
			prisma->InteropCall(view, "showNote", text && *text ? text : "You can't fast travel now.");
			return;
		}
		if (!RE::nsPipboyMenu::CheckHardcoreFastTravel(*place)) {
			REX::INFO("no travel to {:08X}: survival difficulty", marker[0]);
			prisma->InteropCall(view, "showNote", "You can't fast travel there on this difficulty.");
			return;
		}
		Close();
		RunCommand(RE::VTABLE::FastTravelCommand[0], *place);
		REX::INFO("travel to {:08X}, place {}", marker[0], *place);
	}

	// "x y" in the map's units puts the player's own marker there, nothing takes it away.
	void OnMark(const char* a_text, void*)
	{
		if (!open || !a_text) {
			return;
		}
		if (!*a_text) {
			RunCommand(RE::VTABLE::RemoveCustomMapMarkerCommand[0], 0u);
			REX::INFO("map marker removed");
			return;
		}
		struct Spot
		{
			float x{ 0.0f };
			float y{ 0.0f };
			bool  local{ false };
		} spot;
		const std::string_view text{ a_text };
		const auto             x = std::from_chars(text.data(), text.data() + text.size(), spot.x);
		if (x.ec != std::errc{} || x.ptr == text.data() + text.size() || *x.ptr != ' ' ||
			std::from_chars(x.ptr + 1, text.data() + text.size(), spot.y).ec != std::errc{}) {
			return;
		}
		RunCommand(RE::VTABLE::SetCustomMapMarkerCommand[0], spot);
		REX::INFO("map marker at {:.0f}, {:.0f}", spot.x, spot.y);
	}

	// Takes off weapons that just lost their slot.
	void PutAwayUnslotted(RE::PlayerCharacter& a_player)
	{
		std::vector<Row> unslotted;
		{
			const std::scoped_lock   lock{ slotsLock };
			const RE::BSAutoReadLock inventoryLock{ a_player.inventoryList->rwLock };
			for (const auto& item : a_player.inventoryList->data) {
				if (!item.object || !item.object->IsWeapon()) {
					continue;
				}
				std::uint32_t stackID = 0;
				for (auto stack = item.stackData.get(); stack; stack = stack->nextStack.get(), ++stackID) {
					if (stack->IsEquipped() && item.object->GetPlayable(item.GetInstanceData(stackID)) && !loadout.Find(Identify(*item.object, stack->extra.get()))) {
						unslotted.push_back({ item.object, stack });
					}
				}
			}
		}
		for (const auto& row : unslotted) {
			if (const auto found = FindStack(*a_player.inventoryList, row)) {
				const ItemHandle handle{ a_player, found->first };
				ToggleEquip(a_player, handle, found->second);
			}
		}
	}

	// "list row" puts a weapon in primary slot 1 or 2, or takes it out of its slot.
	void OnSlot(const char* a_text, std::optional<std::size_t> a_slot)
	{
		const auto player = RE::PlayerCharacter::GetSingleton();
		RowRequest request;
		if (!open || !limitOn || !player || !player->inventoryList || !a_text || !ParseRow(a_text, request) || player->IsInCombat()) {
			return;
		}
		const auto wanted = RequestedRow(request);
		if (!wanted || !wanted->object->IsWeapon()) {
			return;
		}
		if (const auto found = FindStack(*player->inventoryList, *wanted)) {
			const auto             kind = RowKind(*player->inventoryList, *found);
			const auto             weapon = Identify(*wanted->object, wanted->stack->extra.get());
			const std::scoped_lock lock{ slotsLock };
			if (a_slot) {
				loadout.Put(*a_slot, weapon, kind);
			} else if (const auto slot = loadout.Find(weapon)) {
				loadout.slots[*slot].reset();
			}
		}
		PutAwayUnslotted(*player);
		SendList();
	}

	std::vector<std::uint8_t> ReadGameFile(const std::string& a_path)
	{
		const auto drain = [](RE::BSResourceNiBinaryStream& a_stream) {
			std::vector<std::uint8_t>     out;
			std::array<std::uint8_t, 8192> buffer;
			while (a_stream && out.size() < 64 << 20) {
				const auto got = a_stream.DoRead(buffer.data(), buffer.size());
				if (got == 0) {
					break;
				}
				out.insert(out.end(), buffer.begin(), buffer.begin() + got);
			}
			return out;
		};
		RE::BSResourceNiBinaryStream stream{ a_path.c_str() };
		auto                         out = drain(stream);
		if (out.empty()) {
			// The game may not know yet about a file that was written after it started.
			const std::unique_ptr<RE::BSResourceNiBinaryStream> again{ RE::BSResourceNiBinaryStream::BinaryStreamWithRescan(a_path.c_str()) };
			if (again) {
				out = drain(*again);
			}
		}
		return out;
	}

	// The path of a file as the game looks it up. Records leave the first folder out, and most model files don't.
	std::string GamePath(std::string_view a_folder, std::string a_path)
	{
		std::ranges::replace(a_path, '/', '\\');
		const auto start = std::ranges::search(a_path, a_folder, [](char a_left, char a_right) { return std::tolower(static_cast<unsigned char>(a_left)) == a_right; });
		return start.empty() ? std::format("{}{}", a_folder, a_path) : std::string{ start.begin(), a_path.end() };
	}

	std::uint64_t Hash(std::span<const std::uint8_t> a_data)
	{
		std::uint64_t hash = 14695981039346656037u;
		for (const auto byte : a_data) {
			hash = (hash ^ byte) * 1099511628211u;
		}
		return hash;
	}

	// Writes a file for PrismaUI into the Data folder, unless it is there already. False if the game can't read it.
	bool Store(const std::string& a_path, const std::vector<std::uint8_t>& a_data)
	{
		if (ReadGameFile(a_path) == a_data) {
			return true;
		}
		const std::filesystem::path file{ "Data\\" + a_path };
		std::error_code             error;
		std::filesystem::create_directories(file.parent_path(), error);
		std::ofstream{ file, std::ios::binary | std::ios::trunc }.write(reinterpret_cast<const char*>(a_data.data()), static_cast<std::streamsize>(a_data.size()));
		if (ReadGameFile(a_path) == a_data) {
			return true;
		}
		REX::WARN("the game can't read {}, which was just written", file.string());
		return false;
	}

	// Stores the model that tells PrismaUI where the parts go, named after what is in it. Empty if that fails.
	std::string StorePlaces(const std::vector<Parts::Point>& a_places)
	{
		const auto data = Parts::WriteModel(a_places);
		const auto name = std::format("FieldInventory\\{:016x}.nif", Hash(data));
		return Store("meshes\\" + name, data) ? name : std::string{};
	}

	// Stores a copy of a material with the colors that the game would take from a palette, and returns its name.
	// The first time takes a moment, because the texture has to be made. Empty if that fails.
	std::string StoreColored(const std::vector<std::uint8_t>& a_material)
	{
		static std::map<std::uint64_t, std::string> done;  // failures too, so that each is tried once per session
		const auto                                  hash = Hash(a_material);
		if (const auto found = done.find(hash); found != done.end()) {
			return found->second;
		}
		auto&      name = done[hash];
		const auto material = Palette::Read(a_material);
		if (!material) {
			REX::WARN("colors: a material uses a palette in a way that the panel can't read");
			return name;
		}
		const auto texture = std::format("FieldInventory/{:016x}.dds", hash);
		const auto texturePath = GamePath("textures\\", texture);
		if (ReadGameFile(texturePath).empty()) {
			auto picture = BakeColors(GamePath("textures\\", material->color), GamePath("textures\\", material->palette), material->row);
			if (!picture) {
				return name;
			}
			std::array<std::uint64_t, 4> sum{};
			for (std::size_t i = 0; i < picture->pixels.size(); ++i) {
				sum[i % 4] += picture->pixels[i];
			}
			const auto count = std::max<std::size_t>(picture->pixels.size() / 4, 1);
			REX::INFO("colors: made {} from {}, average {} {} {}", texture, material->color, sum[0] / count, sum[1] / count, sum[2] / count);
			if (!Store(texturePath, Palette::WriteDds(std::move(picture->pixels), picture->width, picture->height))) {
				return name;
			}
		}
		const auto copy = std::format("FieldInventory/{:016x}.bgsm", hash);
		if (Store(GamePath("materials\\", copy), Palette::WithColor(a_material, texture))) {
			name = copy;
		}
		return name;
	}

	struct Swap
	{
		std::string material;
		float       row;  // of the palette, if it is from 0 to 1
	};

	// What the material swap records with these form IDs put in place of each material.
	std::map<std::string, Swap> ReadSwaps(std::string_view a_forms)
	{
		std::map<std::string, Swap> out;
		for (const auto piece : std::views::split(a_forms, ',')) {
			const std::string_view text{ piece.begin(), piece.end() };
			std::uint32_t          id = 0;
			std::from_chars(text.data(), text.data() + text.size(), id, 16);
			const auto form = RE::TESForm::GetFormByID(id);
			if (!form || !form->Is(RE::ENUM_FORM_ID::kMSWP)) {
				continue;
			}
			for (const auto& [from, to] : static_cast<const RE::BGSMaterialSwap*>(form)->swapMap) {
				if (!from.empty() && !to.swapMaterial.empty()) {
					out.insert_or_assign(Palette::SwapKey(from.c_str()), Swap{ to.swapMaterial.c_str(), to.colorRemappingIndex });
				}
			}
		}
		return out;
	}

	// True if the game shows nothing of what has this material: its texture is see-through all over. Some guns hide
	// the parts that don't belong to the fitted barrel this way. PrismaUI would show them.
	bool Invisible(const std::vector<std::uint8_t>& a_material)
	{
		static std::map<std::string, std::uint8_t> strongest;  // by texture
		const auto                                 limit = Parts::CutOut(a_material);
		if (!limit) {
			return false;
		}
		Parts::Reader in{ a_material, a_material[4] < 10 ? Palette::NAMES : Palette::NAMES - 4 };
		in.take(a_material[4] >= 6 ? 1 : 0);
		const auto texture = in.text();
		if (!in.ok || texture.empty()) {
			return false;
		}
		const auto [found, added] = strongest.try_emplace(texture, std::uint8_t{ 255 });
		if (added) {
			if (const auto picture = ReadPicture(GamePath("textures\\", texture), 256)) {
				found->second = 0;
				for (std::size_t i = 3; i < picture->pixels.size(); i += 4) {
					found->second = std::max(found->second, picture->pixels[i]);
				}
			}
			REX::INFO("cut-out texture {}: strongest spot {}, limit {}", texture, found->second, limit);
		}
		return found->second * 4 < limit;  // well below, because the picture is a smaller copy that evens out small spots
	}

	std::string ModelText(const Codex::Model& a_model)
	{
		std::string files;
		std::string swaps;
		for (const auto& file : a_model.files) {
			files += (files.empty() ? "" : ",") + JsonText(file);
		}
		for (const auto swap : a_model.swaps) {
			swaps += std::format("{}{:08X}", swaps.empty() ? "" : ",", swap);
		}
		return std::format("\"models\":[{}],\"swaps\":\"{}\"", files, swaps);
	}

	// The encyclopedia opened: what the player has found.
	void OnCodex(const char*, void*)
	{
		const auto player = RE::PlayerCharacter::GetSingleton();
		if (!open || !player) {
			return;
		}
		// For testing, and for whoever writes the entries.
		const auto all = REX::W32::GetPrivateProfileIntA("Codex", "bShowAll", 0, INI_FILE) != 0;
		const auto json = std::format("{{\"all\":{},{}}}", all, Codex::Progress(*player));
		prisma->InteropCall(view, "showCodex", json.c_str());
		REX::INFO("sent the codex: {} bytes", json.size());
	}

	// The page wants the numbers of these guns, armor and rounds, by their keys split by ";". They are the ones the records
	// have now, so a change to the balance needs no new page data.
	void OnCodexFacts(const char* a_text, void*)
	{
		if (!open || !a_text) {
			return;
		}
		std::string out;
		std::size_t missing = 0;
		for (const auto piece : std::views::split(std::string_view{ a_text }, ';')) {
			const std::string_view key{ piece.begin(), piece.end() };
			const auto             form = Codex::Find(key);
			const auto             object = form ? form->As<RE::TESBoundObject>() : nullptr;
			if (!object) {
				++missing;
				out += std::format("{}{}:{{\"missing\":true}}", out.empty() ? "" : ",", JsonText(key));
				continue;
			}
			out += std::format("{}{}:{{\"name\":{},\"extra\":[{}]", out.empty() ? "" : ",", JsonText(key), JsonText(RE::TESFullName::GetFullName(*form)), ExtraRows(*object, nullptr));
			if (const auto weapon = form->As<RE::TESObjectWEAP>()) {
				const auto now = Codex::Numbers(*weapon);
				out += std::format(",\"damage\":{:.1f},\"typed\":[{}],\"speed\":{:.3f},\"weight\":{:.2f},\"magazine\":{},\"pellets\":{},{}",
					now.damage, TypeRows(weapon->weaponData.damageTypes, false), now.speed, now.weight, now.magazine, now.pellets, ModelText(Codex::GunModel(*weapon)));
			} else if (const auto armor = form->As<RE::TESObjectARMO>()) {
				out += std::format(",\"armor\":{},\"typed\":[{}],\"weight\":{:.2f}", armor->armorData.rating, TypeRows(armor->armorData.damageTypes, true), armor->armorData.weight);
			} else if (const auto ammo = form->As<RE::TESAmmo>()) {
				out += std::format(",\"damage\":{:.1f},\"pierce\":{:.1f},{}", ammo->data.damage, Codex::Pierce(*ammo), ModelText(Codex::ItemModel(*ammo)));
			}
			if (const auto credit = ShowCredits() ? credits.Find(form->GetFormID()) : nullptr) {
				out += std::format(",\"author\":{}", JsonText(credit->author));
			}
			out += '}';
		}
		prisma->InteropCall(view, "showCodexFacts", std::format("{{{}}}", out).c_str());
		if (missing) {
			REX::INFO("codex: {} records are not in this load order", missing);
		}
	}

	// The page wants to show someone in what they wear, see Codex::WornModel.
	void OnCodexLook(const char* a_text, void*)
	{
		if (!open || !a_text) {
			return;
		}
		const auto model = Codex::WornModel(a_text);
		prisma->InteropCall(view, "showCodexLook", std::format("{{\"wear\":{},{}}}", JsonText(a_text), ModelText(model)).c_str());
		REX::INFO("codex: {} models for {}", model.files.size(), a_text);
	}

	// The page asks how to show an item, by its model files and, after a ">", its material swap records. The answer has
	// the files for PrismaUI and the materials to swap. Some of those are our own copies, because PrismaUI doesn't
	// color from palettes. Where a copy can't be made, metal comes out nearly white, so then the answer says to darken
	// the picture.
	void OnModels(const char* a_text, void*)
	{
		if (!open || !a_text) {
			return;
		}
		const auto                start = std::chrono::steady_clock::now();
		std::vector<std::string>  files;
		std::vector<Parts::Model> parts;
		std::string               swaps;
		std::size_t               pale = 0;
		std::size_t               shapes = 0;
		std::size_t               hidden = 0;
		const std::string_view    text{ a_text };
		const auto                split = text.find('>');
		const auto                changes = ReadSwaps(split == text.npos ? std::string_view{} : text.substr(split + 1));
		for (const auto piece : std::views::split(text.substr(0, split), '|')) {
			files.emplace_back(piece.begin(), piece.end());
			auto model = ReadGameFile(GamePath("meshes\\", files.back()));
			auto part = Parts::ReadModel(model);
			if (!part) {
				REX::WARN("model {} can't be read", files.back());
				continue;
			}
			bool                  palette = false;
			std::set<std::string> unseen;
			for (const auto& material : part->materials) {
				const auto key = Palette::SwapKey(material);
				auto       data = ReadGameFile(GamePath("materials\\", material));
				auto       kind = Parts::ReadMaterial(data);
				std::string instead;
				if (const auto change = changes.find(key); change != changes.end()) {
					auto       other = ReadGameFile(GamePath("materials\\", change->second.material));
					const auto otherKind = Parts::ReadMaterial(other);
					if (otherKind != Parts::Material::kUnreadable) {
						data = std::move(other);
						kind = otherKind;
						instead = change->second.material;
						if (kind == Parts::Material::kPalette && change->second.row >= 0 && change->second.row <= 1 && Palette::Read(data)) {
							Palette::SetRow(data, change->second.row);
						}
					} else {
						REX::WARN("material {}, which replaces {}, is missing or in a format that PrismaUI doesn't read", change->second.material, material);
					}
				}
				if (Invisible(data)) {
					unseen.insert(key);
				} else if (kind == Parts::Material::kPalette) {
					if (auto copy = StoreColored(data); !copy.empty()) {
						instead = std::move(copy);
					} else {
						palette = true;
					}
				}
				if (!instead.empty()) {
					swaps += std::format("{}{}|{}", swaps.empty() ? "" : ";", key, instead);
				}
				if (kind == Parts::Material::kUnreadable) {
					REX::WARN("material {} is missing or in a format that PrismaUI doesn't read", material);
				}
			}
			const auto gone = std::erase_if(part->shapes, [&](const Parts::Shape& a_shape) {
				if (!unseen.contains(Palette::SwapKey(a_shape.material))) {
					return false;
				}
				model[a_shape.flags] |= 1;
				return true;
			});
			if (gone) {
				hidden += gone;
				const auto name = std::format("FieldInventory\\{:016x}.nif", Hash(model));
				if (Store("meshes\\" + name, model)) {
					files.back() = name;
				}
			}
			shapes += part->shape;
			pale += part->shape && palette;
			parts.push_back(std::move(*part));
		}

		std::string list;
		if (shapes > 1) {
			if (const auto places = Parts::Places(parts); !places.empty()) {
				if (const auto file = StorePlaces(places); !file.empty()) {
					list = JsonText(file);
				}
			}
		}
		for (const auto& file : files) {
			list += (list.empty() ? "" : ",") + JsonText(file);
		}
		const auto fill = Parts::Filled(parts);
		const auto json = std::format("{{\"key\":{},\"files\":[{}],\"swaps\":{},\"dim\":{},\"along\":{:.3f},\"across\":{:.3f}}}",
			JsonText(a_text), list, JsonText(swaps), pale * 2 > shapes, fill.along, fill.across);
		prisma->InteropCall(view, "showModels", json.c_str());
		REX::INFO("models: {} parts, {} pale, {} hidden, {} materials swapped, fills {:.2f} x {:.2f}, {} ms, {}", shapes, pale, hidden, std::ranges::count(swaps, '|'), fill.along, fill.across,
			std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now() - start).count(), list);
	}

	void Close()
	{
		if (!open) {
			return;
		}
		open = false;
		closedAt = std::chrono::steady_clock::now();
		rows.clear();
		if (prisma->IsValid(view)) {
			prisma->InteropCall(view, "onClose", "");
			prisma->Unfocus(view);
			prisma->Hide(view);
		}
		REX::INFO("closed");
	}

	void SwitchToPipboy();

	void OnPageReady(PrismaView a_view)
	{
		prisma->RegisterConsoleCallback(a_view, [](PrismaView, PRISMA_UI_API::ConsoleMessageLevel, const char* a_message) {
			REX::INFO("page: {}", a_message ? a_message : "");
		});
		prisma->BindGameThreadUIEvent(a_view, "gameEquip", OnEquip, nullptr);
		prisma->BindGameThreadUIEvent(a_view, "gameDrop", OnDrop, nullptr);
		prisma->BindGameThreadUIEvent(a_view, "gameAttach", OnAttach, nullptr);
		prisma->BindGameThreadUIEvent(a_view, "gameFit", OnFit, nullptr);
		prisma->BindGameThreadUIEvent(a_view, "gameSlot1", [](const char* a_text, void*) { OnSlot(a_text, 0); }, nullptr);
		prisma->BindGameThreadUIEvent(a_view, "gameSlot2", [](const char* a_text, void*) { OnSlot(a_text, 1); }, nullptr);
		prisma->BindGameThreadUIEvent(a_view, "gameUnslot", [](const char* a_text, void*) { OnSlot(a_text, std::nullopt); }, nullptr);
		prisma->BindGameThreadUIEvent(a_view, "gameModels", OnModels, nullptr);
		prisma->BindGameThreadUIEvent(a_view, "gameTab", OnTab, nullptr);
		prisma->BindGameThreadUIEvent(a_view, "gameCodex", OnCodex, nullptr);
		prisma->BindGameThreadUIEvent(a_view, "gameCodexFacts", OnCodexFacts, nullptr);
		prisma->BindGameThreadUIEvent(a_view, "gameCodexLook", OnCodexLook, nullptr);
		prisma->BindGameThreadUIEvent(a_view, "gameQuest", OnQuest, nullptr);
		prisma->BindGameThreadUIEvent(a_view, "gameRadio", OnRadio, nullptr);
		prisma->BindGameThreadUIEvent(a_view, "gameMapPicture", OnMapPicture, nullptr);
		prisma->BindGameThreadUIEvent(a_view, "gameArt", OnArt, nullptr);
		prisma->BindGameThreadUIEvent(a_view, "gameGhost", OnGhost, nullptr);
		prisma->BindGameThreadUIEvent(a_view, "gameRigState", OnRigState, nullptr);
		prisma->BindGameThreadUIEvent(a_view, "gameRigDo", OnRigDo, nullptr);
		prisma->BindGameThreadUIEvent(a_view, "gameTravel", OnTravel, nullptr);
		prisma->BindGameThreadUIEvent(a_view, "gameMark", OnMark, nullptr);
		prisma->BindGameThreadUIEvent(a_view, "gameClose", [](const char*, void*) { Close(); }, nullptr);
		prisma->BindGameThreadUIEvent(a_view, "gamePipboy", [](const char*, void*) { SwitchToPipboy(); }, nullptr);
		prisma->BindGameThreadUIEvent(a_view, "gameRig", [](const char*, void*) {
			if (open && openRig) {
				Close();
				openRig();
			}
		}, nullptr);
		prisma->BindGameThreadUIEvent(a_view, "gameRefresh", [](const char*, void*) {
			if (open) {
				SendList();
				if (const auto player = RE::PlayerCharacter::GetSingleton()) {
					LogCopies(*player, std::exchange(lastChanged, nullptr));
				}
			}
		}, nullptr);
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
		if (!inGame || !prisma || !ui || ui->GameIsPaused() || ui->GetMenuOpen("PipboyMenu") || prisma->IsAnyPanelVisible(view)) {
			return;
		}
		EnsureView();
		if (!view || !pageReady) {
			RE::SendHUDMessage::ShowHUDMessage("The inventory panel is still loading", nullptr, false, false);
			return;
		}

		prisma->Show(view);
		if (!prisma->Focus(view, true)) {
			REX::ERROR("PrismaUI did not give the panel the keyboard and mouse");
			prisma->Hide(view);
			return;
		}
		open = true;
		REX::INFO("opened");
		SendList();
	}

	// The Pip-Boy key opens the panel instead, and a key of its own opens the Pip-Boy. The game's handler keeps
	// doing everything else: whether the Pip-Boy may open now, the light on a held key, calling off a companion.
	// Terminals, holotapes and scripts open the Pip-Boy in other ways and are not touched.
	struct PipboyKey
	{
		// In the order of the dropdown in MCM's config.json. Windows virtual key codes.
		static constexpr std::array<std::int32_t, 15> KEYS{ 0, 'B', 'F', 'G', 'H', 'K', 'L', 'N', 'O', 'P', 'U', 'V', 'X', 'Y', 'Z' };

		static void LoadSettings()
		{
			const auto read = [](const char* a_key, std::int32_t a_default) {
				const auto value = static_cast<std::int32_t>(REX::W32::GetPrivateProfileIntA("Pipboy", a_key, a_default, DEFAULTS_FILE));
				return static_cast<std::int32_t>(REX::W32::GetPrivateProfileIntA("Pipboy", a_key, value, SETTINGS_FILE));
			};
			opensPanel = read("bKeyOpensPanel", 1) != 0;
			const auto index = read("iKey", 9);
			key = index >= 0 && index < static_cast<std::int32_t>(KEYS.size()) ? KEYS[static_cast<std::size_t>(index)] : 0;
			REX::INFO("the Pip-Boy key opens {}, key {} opens the Pip-Boy", opensPanel ? "the panel" : "the Pip-Boy", key);
		}

		// Which keys open the Pip-Boy, and what else our key does, as set in the game's controls.
		static void LogControls()
		{
			const auto controls = RE::ControlMap::GetSingleton();
			const auto context = controls ? controls->controlMaps[std::to_underlying(RE::UserEvents::INPUT_CONTEXT_ID::kMainGameplay)] : nullptr;
			if (!context) {
				return;
			}
			for (const auto& mapping : context->deviceMappings[std::to_underlying(RE::INPUT_DEVICE::kKeyboard)]) {
				const std::string_view name{ mapping.eventID.c_str() };
				if (name == "Pipboy" || name.starts_with("Quick")) {
					REX::INFO("control {}: key {}", name, mapping.inputKey);
				} else if (key != 0 && mapping.inputKey == key) {
					REX::WARN("key {} is also the control {}", key, name);
				}
			}
		}

		// The game's handler goes by the name of the control, so our key borrows it for the length of the call.
		class Borrowed
		{
		public:
			explicit Borrowed(const RE::InputEvent* a_event)
			{
				const auto button = a_event ? a_event->As<RE::ButtonEvent>() : nullptr;
				const auto ui = RE::UI::GetSingleton();
				if (key == 0 || !button || button->device != RE::INPUT_DEVICE::kKeyboard || button->idCode != key || !ui ||
					ui->GetMenuOpen("WorkshopMenu") || ui->GetMenuOpen("DialogueMenu") ||
					ui->GetMenuOpen("PipboyMenu")) {  // FallUI's map uses P to center on the player
					return;
				}
				event = const_cast<RE::ButtonEvent*>(button);
				name = std::exchange(event->strUserEvent, RE::BSFixedString{ "Pipboy" });
			}
			~Borrowed()
			{
				if (event) {
					event->strUserEvent = name;
				}
			}
			Borrowed(const Borrowed&) = delete;
			Borrowed& operator=(const Borrowed&) = delete;

			explicit operator bool() const { return event != nullptr; }

		private:
			RE::ButtonEvent*  event{ nullptr };
			RE::BSFixedString name;
		};

		static bool ShouldHandle(RE::BSInputEventUser* a_handler, const RE::InputEvent* a_event)
		{
			const Borrowed borrowed{ a_event };
			return shouldHandle(a_handler, a_event);
		}

		static void OnButton(RE::BSInputEventUser* a_handler, const RE::ButtonEvent* a_event)
		{
			const Borrowed borrowed{ a_event };
			// The shortcuts to the map, quests and so on have other names, and the panel has no gamepad controls.
			forPanel = !borrowed && a_event && a_event->device == RE::INPUT_DEVICE::kKeyboard && a_event->strUserEvent == "Pipboy";
			onButton(a_handler, a_event);
			forPanel = false;
		}

		static void OpenPipboy(RE::PipboyManager* a_manager, const RE::BSFixedString& a_menu)
		{
			if (forPanel && opensPanel && CanOpen()) {
				GameThread::AddTask("panel by the Pip-Boy key", Toggle);
				return;
			}
			openPipboy(a_manager, a_menu);
		}

		static bool CanOpen()
		{
			return inGame && prisma && view && pageReady && prisma->IsValid(view) && !prisma->IsAnyPanelVisible(view);
		}

		static void Install()
		{
			if (!HookCall(REL::ID(181358), 0x23F, OpenPipboy, openPipboy)) {
				REX::ERROR("this Fallout4.exe is not laid out as expected, so the Pip-Boy key keeps opening the Pip-Boy");
				return;
			}
			REL::Relocation<std::uintptr_t> vtable{ RE::VTABLE::PipboyHandler[0] };
			shouldHandle = reinterpret_cast<decltype(shouldHandle)>(vtable.write_vfunc(0x1, ShouldHandle));
			onButton = reinterpret_cast<decltype(onButton)>(vtable.write_vfunc(0x8, OnButton));
		}

		// From the panel: closes it and lets PlayerUpdate press the Pip-Boy's key once the game runs again.
		// Opening the Pip-Boy directly instead left it stuck halfway, with the controls locked.
		static void SwitchToPipboy()
		{
			Close();
			waited = 0.0F;
			frames = 0;
			state = State::kWaiting;
			REX::INFO("switching to the Pip-Boy");
		}

		// A short press, given to the game's own handler. It makes the usual checks and takes the usual way,
		// including what other mods changed about it.
		static void PressKey()
		{
			const auto controls = RE::MenuControls::GetSingleton();
			const auto handler = controls ? reinterpret_cast<RE::BSInputEventUser*>(controls->pipboyHandler) : nullptr;
			if (!handler || !onButton) {
				REX::ERROR("the game's Pip-Boy key handler is missing");
				state = State::kIdle;
				return;
			}
			static const REL::Relocation<std::uintptr_t> vtable{ RE::VTABLE::ButtonEvent[0] };
			RE::ButtonEvent                              event;
			*reinterpret_cast<std::uintptr_t*>(&event) = vtable.address();
			event.device = RE::INPUT_DEVICE::kKeyboard;
			event.eventType = RE::INPUT_EVENT_TYPE::kButton;
			event.strUserEvent = "Pipboy";
			event.value = 1.0F;
			event.heldDownSecs = 0.0F;
			onButton(handler, &event);
			event.value = 0.0F;
			event.heldDownSecs = 0.05F;
			event.handled = RE::InputEvent::HANDLED_RESULT::kUnhandled;
			onButton(handler, &event);  // not our own hook, which would open the panel
			waited = 0.0F;
			state = State::kOpening;
			const auto pipboy = RE::PipboyManager::GetSingleton();
			REX::INFO("pressed the Pip-Boy key: {}", pipboy && pipboy->pipboyOpening ? "opening" : "not opening yet");
		}

		// Each frame the game isn't paused, on the main thread.
		static void Update(float a_delta)
		{
			if (state == State::kIdle) {
				return;
			}
			const auto ui = RE::UI::GetSingleton();
			if (!inGame || open || !ui) {
				state = State::kIdle;
				return;
			}
			if (state == State::kWaiting) {
				// PrismaUI gives the keys back a little after it closes.
				if (!ui->GameIsPaused() && ++frames >= 10) {
					PressKey();
				}
				return;
			}
			waited += a_delta;
			if (waited < 4.0F) {
				return;
			}
			state = State::kIdle;
			const auto pipboy = RE::PipboyManager::GetSingleton();
			if (!pipboy || ui->GetMenuOpen("PipboyMenu") || !pipboy->pipboyOpening) {
				REX::WARN("the Pip-Boy did not open");
				return;
			}
			// What the game does itself when the opening animation can't play.
			pipboy->ClosedownPipboy();  // nothing unless it got as far as switching the screen on
			pipboy->OnPipboyOpenAnimFailed();
			REX::ERROR("the Pip-Boy got stuck while opening, so it was called off");
			RE::SendHUDMessage::ShowHUDMessage("The Pip-Boy did not open. Try its key.", nullptr, false, false);
		}

		static void Opened()
		{
			if (state.exchange(State::kIdle) != State::kIdle) {
				REX::INFO("the Pip-Boy is open");
			}
		}

		enum class State
		{
			kIdle,
			kWaiting,  // for the game to run again
			kOpening   // the key was pressed
		};
		static inline std::atomic<State> state{ State::kIdle };
		static inline float              waited{ 0.0F };
		static inline int                frames{ 0 };

		static inline std::int32_t key{ 0 };
		static inline bool         opensPanel{ false };
		static inline bool         forPanel{ false };

		static inline bool (*shouldHandle)(RE::BSInputEventUser*, const RE::InputEvent*){ nullptr };
		static inline void (*onButton)(RE::BSInputEventUser*, const RE::ButtonEvent*){ nullptr };
		static inline void (*openPipboy)(RE::PipboyManager*, const RE::BSFixedString&){ nullptr };
	};

	void SwitchToPipboy()
	{
		if (open) {
			PipboyKey::SwitchToPipboy();
		}
	}

	// A key for each weapon slot. The game's own keys 1 to 12 use the favorites, and their handler decides when
	// that is allowed. Ours go through it under the name of a favorite, so the same rules hold for them, and a
	// favorite on the same key gives way.
	struct WeaponKeys
	{
		static void LoadSettings()
		{
			std::array<std::int32_t, Slots::KEYED.size()> codes{};
			for (std::size_t i = 0; i < codes.size(); ++i) {
				const auto fallback = static_cast<std::int32_t>(i) + 1;
				const auto shipped = static_cast<std::int32_t>(REX::W32::GetPrivateProfileIntA("WeaponKeys", NAMES[i], fallback, DEFAULTS_FILE));
				codes[i] = Slots::KeyCode(static_cast<std::int32_t>(REX::W32::GetPrivateProfileIntA("WeaponKeys", NAMES[i], shipped, SETTINGS_FILE)));
			}
			keys = codes;
			REX::INFO("weapon keys: sidearm {}, primary 1 {}, primary 2 {}, melee {}", codes[0], codes[1], codes[2], codes[3]);
		}

		static void Install()
		{
			// The second vtable is the one of BSInputEventUser.
			REL::Relocation<std::uintptr_t> vtable{ RE::VTABLE::FavoritesManager[1] };
			shouldHandle = reinterpret_cast<decltype(shouldHandle)>(vtable.write_vfunc(0x1, ShouldHandle));
			onButton = reinterpret_cast<decltype(onButton)>(vtable.write_vfunc(0x8, OnButton));
		}

		// For the page, in the order of the slots. 0 where a slot has no key.
		static std::int32_t KeyOf(std::size_t a_slot)
		{
			const auto found = std::ranges::find(Slots::KEYED, a_slot);
			return found == Slots::KEYED.end() ? 0 : keys[static_cast<std::size_t>(found - Slots::KEYED.begin())];
		}

		// Each frame the game isn't paused, on the main thread. A gun equipped while the hands were empty or the old
		// one was put away stays down, so this raises it once the game has it.
		static void Update(RE::PlayerCharacter& a_player, float a_delta)
		{
			if (raiseIn <= 0.0F || (raiseIn -= a_delta) > 0.0F) {
				return;
			}
			if (a_player.weaponState == RE::WEAPON_STATE::kSheathed) {
				a_player.DrawWeaponMagicHands(true);
			}
		}

	private:
		static constexpr std::array<const char*, Slots::KEYED.size()> NAMES{ "iSidearm", "iPrimary1", "iPrimary2", "iMelee" };

		// The slot whose key this is, while the slots are in use.
		static std::optional<std::size_t> SlotOf(const RE::InputEvent* a_event)
		{
			const auto button = limitOn && a_event ? a_event->As<RE::ButtonEvent>() : nullptr;
			if (!button || button->device != RE::INPUT_DEVICE::kKeyboard || button->idCode == 0) {
				return std::nullopt;
			}
			const auto found = std::ranges::find(keys, static_cast<std::int32_t>(button->idCode));
			return found == keys.end() ? std::nullopt : std::optional{ Slots::KEYED[static_cast<std::size_t>(found - keys.begin())] };
		}

		static bool ShouldHandle(RE::BSInputEventUser* a_handler, const RE::InputEvent* a_event)
		{
			if (!SlotOf(a_event)) {
				return shouldHandle(a_handler, a_event);
			}
			const auto event = const_cast<RE::ButtonEvent*>(a_event->As<RE::ButtonEvent>());
			const auto name = std::exchange(event->strUserEvent, RE::BSFixedString{ "Quickkey1" });
			const bool allowed = shouldHandle(a_handler, a_event);
			event->strUserEvent = name;
			return allowed;
		}

		static void OnButton(RE::BSInputEventUser* a_handler, const RE::ButtonEvent* a_event)
		{
			const auto slot = SlotOf(a_event);
			if (!slot) {
				onButton(a_handler, a_event);
				return;
			}
			if (a_event->QJustPressed()) {
				GameThread::AddTask("weapon key", [slot = *slot]() { Use(slot); });
			}
			const_cast<RE::ButtonEvent*>(a_event)->handled = RE::InputEvent::HANDLED_RESULT::kStop;  // as the game does
		}

		struct Found
		{
			std::uint32_t index;
			std::uint32_t stackID;
			bool          equipped;
		};

		// The slot's weapon in the inventory. Of two equal copies, the one in hand.
		static std::optional<Found> Find(RE::BGSInventoryList& a_inventory, const Slots::Weapon& a_weapon)
		{
			std::optional<Found>     out;
			const RE::BSAutoReadLock lock{ a_inventory.rwLock };
			for (std::uint32_t index = 0; index < a_inventory.data.size(); ++index) {
				const auto& item = a_inventory.data[index];
				if (!item.object || item.object->GetFormID() != a_weapon.form) {
					continue;
				}
				std::uint32_t stackID = 0;
				for (auto stack = item.stackData.get(); stack; stack = stack->nextStack.get(), ++stackID) {
					if (Identify(*item.object, stack->extra.get()) == a_weapon && (!out || stack->IsEquipped())) {
						out = Found{ index, stackID, stack->IsEquipped() };
					}
				}
			}
			return out;
		}

		static void Use(std::size_t a_slot)
		{
			const auto player = RE::PlayerCharacter::GetSingleton();
			if (!inGame || open || !player || !player->inventoryList) {
				return;
			}
			std::optional<Slots::Weapon> weapon;
			{
				const std::scoped_lock lock{ slotsLock };
				TidySlots(*player);
				weapon = loadout.slots[a_slot];
			}
			const auto found = weapon ? Find(*player->inventoryList, *weapon) : std::nullopt;
			if (!found) {
				REX::INFO("weapon key: slot {} is empty", a_slot);
				RE::SendHUDMessage::ShowHUDMessage(EMPTY[a_slot], nullptr, true, false);
				return;
			}
			if (found->equipped) {
				// The same key again puts the weapon away. Not in the middle of a reload, which would be lost.
				const auto state = player->weaponState;
				const bool drawn = state == RE::WEAPON_STATE::kWantToDraw || state == RE::WEAPON_STATE::kDrawing || state == RE::WEAPON_STATE::kDrawn;
				if (player->gunState != RE::GUN_STATE::kReloading) {
					raiseIn = 0.0F;
					player->DrawWeaponMagicHands(!drawn);
				}
				REX::INFO("weapon key: slot {}, {:08X} {}", a_slot, weapon->form, drawn ? "put away" : "raised");
				return;
			}
			const ItemHandle handle{ *player, found->index };
			const bool       done = ToggleEquip(*player, handle, found->stackID);
			if (done) {
				raiseIn = 0.5F;
				if (player->currentProcess) {
					player->currentProcess->Update3DModel(player, true);  // as the game does after a quick key
				}
			}
			REX::INFO("weapon key: slot {}, {:08X} {}", a_slot, weapon->form, done ? "equipped" : "refused by the game");
		}

		static constexpr std::array<const char*, Slots::COUNT> EMPTY{
			"Your first primary slot is empty.", "Your second primary slot is empty.", "Your sidearm slot is empty.", "Your melee slot is empty.", ""
		};

		static inline std::array<std::int32_t, Slots::KEYED.size()> keys{};
		static inline float                                         raiseIn{ 0.0F };

		static inline bool (*shouldHandle)(RE::BSInputEventUser*, const RE::InputEvent*){ nullptr };
		static inline void (*onButton)(RE::BSInputEventUser*, const RE::ButtonEvent*){ nullptr };
	};

	std::int32_t PrimaryKey(std::size_t a_slot)
	{
		return WeaponKeys::KeyOf(a_slot);
	}

	struct PlayerUpdate
	{
		static void Hook(RE::PlayerCharacter* a_player, float a_delta)
		{
			original(a_player, a_delta);
			GameThread::Check("player update");
			PipboyKey::Update(a_delta);
			WeaponKeys::Update(*a_player, a_delta);
			Footsteps::Update(*a_player, a_delta);
		}

		static inline REL::Relocation<decltype(&Hook)> original;
	};

	// MCM opens from the pause menu and saves each change right away.
	class MenuSink : public RE::BSTEventSink<RE::MenuOpenCloseEvent>
	{
		RE::BSEventNotifyControl ProcessEvent(const RE::MenuOpenCloseEvent& a_event, RE::BSTEventSource<RE::MenuOpenCloseEvent>*) override
		{
			if (!a_event.opening && a_event.menuName == std::string_view{ "PauseMenu" }) {
				GameThread::AddTask("Pip-Boy key settings", PipboyKey::LoadSettings);
				GameThread::AddTask("weapon key settings", WeaponKeys::LoadSettings);
			}
			if (a_event.opening && a_event.menuName == std::string_view{ "PipboyMenu" }) {
				PipboyKey::Opened();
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
			if (button && button->device == RE::INPUT_DEVICE::kKeyboard && button->idCode == openKey && button->QJustPressed()) {
				GameThread::AddTask("panel by its own key", Toggle);
			}
			return false;
		}
	};

	void Start()
	{
		static KeyHandler handler;

		prisma = PRISMA_UI_API::RequestPluginAPI<PRISMA_UI_API::IVPrismaUI11>();
		if (!prisma) {
			limitOn = false;  // without the panel the player couldn't free a slot
			REX::ERROR("PrismaUI is missing or older than this panel needs, so the panel and the weapon slots are off");
			return;
		}
		if (REX::W32::GetPrivateProfileIntA("Slots", "bLimit", 1, INI_FILE) == 0) {
			limitOn = false;
		}
		LoadSidearms();
		LoadCredits();
		extraRows = ItemCardRows::Request();
		if (!extraRows) {
			REX::WARN("ItemCardInfo.dll is missing or older than 0.6.0, so its rows are not shown");
		}
		openRig = RigAPI::RequestOpen();
		rigState = RigAPI::Request<RigState>("Rig_State");
		rigCommand = RigAPI::Request<RigCommand>("Rig_Command");
		REX::INFO("weapon slots {}", limitOn ? "on" : "off");
		openKey = static_cast<std::int32_t>(REX::W32::GetPrivateProfileIntA("Controls", "iOpenKey", 122, INI_FILE));
		if (const auto controls = RE::MenuControls::GetSingleton(); controls && openKey != 0) {
			controls->RegisterHandler(&handler);
		}
		static EquipSink equipSink;
		RE::TESEquipEvent::GetEventSource()->RegisterSink(&equipSink);
		Codex::Start();
		static MenuSink menuSink;
		if (const auto ui = RE::UI::GetSingleton()) {
			ui->RegisterSink(&menuSink);
		}
		PipboyKey::LoadSettings();
		PipboyKey::LogControls();
		PipboyKey::Install();
		WeaponKeys::LoadSettings();
		WeaponKeys::Install();
		REL::Relocation<std::uintptr_t> vtable{ RE::PlayerCharacter::VTABLE[0] };
		PlayerUpdate::original = vtable.write_vfunc(0xCF, PlayerUpdate::Hook);
		REX::INFO("ready, key {}", openKey);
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
			if (const auto player = RE::PlayerCharacter::GetSingleton()) {
				const std::scoped_lock lock{ slotsLock };
				TidySlots(*player);
			}
			break;
		default:
			break;
		}
	}
}

// See include/GunSlotsAPI.h.
extern "C" __declspec(dllexport) bool FieldInventory_GunSlots(GunSlots::Add a_add, void* a_context)
{
	const auto player = RE::PlayerCharacter::GetSingleton();
	if (!limitOn || !inGame || !player || !player->inventoryList || !a_add) {
		return false;
	}
	const std::scoped_lock   lock{ slotsLock };
	const RE::BSAutoReadLock inventoryLock{ player->inventoryList->rwLock };
	std::array<bool, 3>      done{};
	for (const auto& item : player->inventoryList->data) {
		const auto weapon = item.object ? item.object->As<RE::TESObjectWEAP>() : nullptr;
		if (!weapon || std::ranges::none_of(loadout.slots, [&](const auto& a_slot) { return a_slot && a_slot->form == weapon->GetFormID(); })) {
			continue;
		}
		std::uint32_t stackID = 0;
		for (auto stack = item.stackData.get(); stack; stack = stack->nextStack.get(), ++stackID) {
			const auto slot = loadout.Find(Identify(*weapon, stack->extra.get()));
			if (!slot || *slot >= done.size() || std::exchange(done[*slot], true)) {
				continue;
			}
			const auto  instance = item.GetInstanceData(stackID);
			const auto& data = instance ? *static_cast<const RE::TESObjectWEAP::InstanceData*>(instance) : weapon->weaponData;
			const auto  name = item.GetDisplayFullName(stackID);
			const GunSlots::Gun gun{ static_cast<std::uint32_t>(*slot), weapon->GetFormID(), data.ammo ? data.ammo->GetFormID() : 0, data.ammoCapacity, name ? name : "" };
			a_add(a_context, &gun);
		}
	}
	return true;
}

// F4SE 0.6.23 loads a plugin only if it exports F4SEPlugin_Query as well as F4SEPlugin_Load.
F4SE_PLUGIN_QUERY(const F4SE::QueryInterface* a_f4se, F4SE::PluginInfo* a_info)
{
	a_info->infoVersion = F4SE::PluginInfo::kVersion;
	a_info->name = "FieldInventory";
	a_info->version = 1;
	return !a_f4se->IsEditor() && a_f4se->RuntimeVersion() == F4SE::RUNTIME_1_10_163;
}

F4SE_PLUGIN_LOAD(const F4SE::LoadInterface* a_f4se)
{
	if (a_f4se->IsEditor() || a_f4se->RuntimeVersion() != F4SE::RUNTIME_1_10_163) {
		return false;
	}
	Startup::Init(a_f4se, { .trampoline = true, .trampolineSize = 128 });

	// Both are in the function that the Pip-Boy, quick keys and container menu equip with (1.10.163 disassembly):
	// its question whether the item may be equipped, and its general message when it may not.
	if (!HookCall(REL::ID(332489), 0x1CF, RefusalText::Hook, RefusalText::original) ||
		!HookCall(REL::ID(332489), 0x17A, CanEquip::Hook, CanEquip::original)) {
		limitOn = false;
		REX::ERROR("this Fallout4.exe is not laid out as expected, so the weapon slots are off");
	}

	const auto save = F4SE::GetSerializationInterface();
	save->SetUniqueID('IMFI');
	save->SetSaveCallback(SaveAll);
	save->SetLoadCallback(LoadAll);
	save->SetRevertCallback(Revert);
	F4SE::GetMessagingInterface()->RegisterListener(OnMessage);
	return true;
}
