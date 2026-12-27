#include "FireRate.h"
#include "Text.h"
#include "Wording.h"

#include <DerivedStatsAPI.h>
#include <GunNoiseAPI.h>
#include <ItemCardRowsAPI.h>
#include <ModCredits.h>
#include <Startup.h>
#include <WeaponStrengthAPI.h>

#include <atomic>
#include <chrono>
#include <cstring>
#include <fstream>

namespace
{
	const RE::BGSListForm* powerArmorWeapons{ nullptr };

	// The global with each ammo's armor pierce. It is read each time a card is built, so console changes show too.
	std::unordered_map<const RE::TESForm*, const RE::TESGlobal*> pierceByAmmo;  // filled once, before any save loads

	ModCredits::Table credits;  // filled once, before any save loads

	FireRate::Table         fireRates;      // filled once, before any save loads
	FireRate::AutomaticGuns automaticGuns;  // likewise
	std::uint32_t           fireRateCalls = 0;
	std::uint32_t           attachmentCalls = 0;

	// Null without WeaponStrength.
	WeaponStrength::Function strengthNeeded{ nullptr };

	// Null without DerivedStats.
	DerivedStats::Function enduranceNeeded{ nullptr };

	// Null without GunNoise.
	GunNoise::Function shotNoise{ nullptr };

	// Without DamageThreshold armor is still a resistance, and the texts stay as they are.
	bool thresholds{ false };

	// The game groups all "$dr" rows of a card under one label, with an icon for each damage type. Poison and radiation
	// don't follow the armor rule, so they get a row of their own. The numbers are the game's, as in the table that
	// AddItemCardInfoEntry's callers read: physical 1, poison 2, fire 3, energy and electric 4, cold 5, radiation 6.
	const char* ResistanceLabel(std::uint32_t a_damageType)
	{
		switch (a_damageType) {
		case 2:
			return "Poison Resist";
		case 6:
			return "Rad Resist";
		default:
			return nullptr;
		}
	}

	constexpr std::uint32_t ENERGY = 4;

	// How much of an item's typed damage or armor is electric. The game adds it to energy on the card.
	float Electric(const RE::TESBoundObject* a_object, const RE::TBO_InstanceData* a_instance)
	{
		if (!thresholds || !a_object) {
			return 0.0f;
		}
		const auto data = a_instance ? a_instance : a_object->GetBaseInstanceData();
		if (!data) {
			return 0.0f;
		}
		const auto types = a_object->Is(RE::ENUM_FORM_ID::kARMO) ? static_cast<const RE::TESObjectARMO::InstanceData*>(data)->damageTypes :
		                   a_object->IsWeapon()                    ? static_cast<const RE::TESObjectWEAP::InstanceData*>(data)->damageTypes :
		                                                             nullptr;
		const auto stats = RE::ActorValue::GetSingleton();
		if (!types || !stats) {
			return 0.0f;
		}
		float sum = 0.0f;
		for (const auto& entry : *types) {
			const auto type = entry.first ? entry.first->As<RE::BGSDamageType>() : nullptr;
			if (type && type->data.resistance && type->data.resistance == stats->electricalResistance) {
				sum += static_cast<float>(entry.second.i);
			}
		}
		return sum;
	}

	struct Row
	{
		std::string label;
		std::string value;
	};

	// The switch PowerArmorWeapons itself reads: MCM's shipped default, then what the player changed.
	bool PlayerNeedsPowerArmor()
	{
		const auto value = REX::W32::GetPrivateProfileIntA("Restrict", "bPlayer", 1, ".\\Data\\MCM\\Config\\PowerArmorWeapons\\settings.ini");
		return REX::W32::GetPrivateProfileIntA("Restrict", "bPlayer", static_cast<std::int32_t>(value), ".\\Data\\MCM\\Settings\\PowerArmorWeapons.ini") != 0;
	}

	// The MCM switch. The Pip-Boy builds the cards of all items at once, so the files are read at most once a second.
	bool ShowCredits()
	{
		using Clock = std::chrono::steady_clock;
		static std::atomic<Clock::rep> nextRead{ 0 };
		static std::atomic_bool        show{ true };

		if (const auto now = Clock::now().time_since_epoch(); now.count() >= nextRead.load()) {
			nextRead = (now + std::chrono::duration_cast<Clock::duration>(std::chrono::seconds(1))).count();
			const auto value = REX::W32::GetPrivateProfileIntA("Credits", "bShow", 1, ".\\Data\\MCM\\Config\\ItemCardInfo\\settings.ini");
			show = REX::W32::GetPrivateProfileIntA("Credits", "bShow", static_cast<std::int32_t>(value), ".\\Data\\MCM\\Settings\\ItemCardInfo.ini") != 0;
		}
		return show;
	}

	// Everything but the mod author. a_instance is the item with its attachments, or null. a_electric is from Electric.
	// Other plugins show these too, through ItemCardInfo_Rows, so a new row belongs in here.
	std::vector<Row> RowsFor(const RE::TESForm* a_item, const RE::TBO_InstanceData* a_instance, float a_electric)
	{
		std::vector<Row> rows;
		if (!a_item) {
			return rows;
		}
		if (a_item->IsWeapon()) {
			if (powerArmorWeapons && powerArmorWeapons->ContainsItem(a_item) && PlayerNeedsPowerArmor()) {
				rows.push_back({ "Requires", "Power armor" });
			}
			if (const auto strength = strengthNeeded ? strengthNeeded(a_item, a_instance) : 0.0f; strength > 0.0f) {
				rows.push_back({ "Strength", std::format("{:g}", strength) });
			}
			if (const auto noise = shotNoise ? shotNoise(a_item, a_instance) : -1; noise >= 0) {
				rows.push_back({ "Noise", std::format("{}", noise) });
			}
			if (a_electric > 0.0f) {
				// Kept in the game's own damage too, because FallUI's lists add that up.
				rows.push_back({ "Electric part", std::format("{:g}", a_electric) });
			}
		} else if (a_item->Is(RE::ENUM_FORM_ID::kARMO)) {
			bool fullSet = false;
			if (const auto endurance = enduranceNeeded ? enduranceNeeded(a_item, a_instance, &fullSet) : 0.0f; endurance > 0.0f) {
				// In the label, because the value's field has room for about five letters.
				rows.push_back({ fullSet ? "Endurance (full set)" : "Endurance", std::format("{:g}", endurance) });
			}
			if (a_electric > 0.0f) {
				rows.push_back({ "Electric Threshold", std::format("{:g}", a_electric) });
			}
		} else if (const auto ammo = a_item->As<RE::TESAmmo>()) {
			if (ammo->data.damage > 0.0f) {
				rows.push_back({ "Damage", std::format("{:g}", ammo->data.damage) });
			}
			if (const auto it = pierceByAmmo.find(ammo); it != pierceByAmmo.end()) {
				if (auto text = ArmorText(it->second->value); !text.empty()) {
					rows.push_back({ "Enemy armor", std::move(text) });
				}
			}
		}
		return rows;
	}

	// What the author made. At a workbench the attachments name theirs too, so there "By Niero" could mean either.
	std::string MakerLabel(const RE::TESForm& a_item, bool a_atWorkbench)
	{
		if (a_atWorkbench) {
			if (const auto weapon = a_item.As<RE::TESObjectWEAP>()) {
				return weapon->weaponData.type.get() == RE::WEAPON_TYPE::kGun ? "Gun by " : "Weapon by ";
			}
			if (a_item.Is(RE::ENUM_FORM_ID::kARMO)) {
				return "Armor by ";
			}
		}
		return "By ";
	}

	// All rows for the game's own cards.
	std::vector<Row> CardRowsFor(const RE::TESForm* a_item, const RE::TBO_InstanceData* a_instance, float a_electric, bool a_atWorkbench = false)
	{
		auto rows = RowsFor(a_item, a_instance, a_electric);
		if (const auto credit = a_item ? credits.Find(a_item->GetFormID()) : nullptr; credit && ShowCredits()) {
			// The name goes in the label, because the value's field has room for about five letters.
			rows.push_back({ MakerLabel(*a_item, a_atWorkbench) + credit->shortAuthor, " " });
		}
		return rows;
	}

	// The Pip-Boy keeps its cards as data of its own.
	struct PipboyCard
	{
		static void Hook(RE::PipboyInventoryData* a_this, const RE::BGSInventoryItem* a_item, const RE::BGSInventoryItem::Stack* a_stack, RE::PipboyObject* a_data)
		{
			original(a_this, a_item, a_stack, a_data);

			const auto object = a_item ? a_item->object : nullptr;
			const auto instance = a_stack && a_stack->extra ? a_stack->extra->GetInstanceData() : nullptr;
			const auto electric = Electric(object, instance);
			const auto rows = CardRowsFor(object, instance, electric);
			if (rows.empty() && !thresholds) {
				return;
			}
			// The name under which the game has just stored the rows, "ItemCardInfoList".
			static const REL::Relocation<const RE::BSFixedString*> listName{ REL::ID(1473054) };
			if (const auto list = a_data->GetMember<RE::PipboyArray*>(*listName)) {
				if (thresholds) {
					SplitResistances(*list, electric);
				}
				for (const auto& row : rows) {
					AddTextRow(a_this, row.label.c_str(), row.value.c_str(), list);
				}
			}
		}

		// Null if the row has no such member or it holds another type.
		template <class T>
		static RE::PipboyPrimitiveValue<T>* Member(RE::PipboyObject& a_entry, const char* a_name)
		{
			const auto member = a_entry.GetMember<RE::PipboyValue*>(a_name);
			return member && member->GetType() == RE::PipboyPrimitiveValue<T>::Traits::TYPE ? static_cast<RE::PipboyPrimitiveValue<T>*>(member) : nullptr;
		}

		static void SplitResistances(RE::PipboyArray& a_list, float a_electric)
		{
			for (const auto element : a_list.elements) {
				if (!element || element->GetType() != RE::PipboyValue::SERIALIZATION_DATA_TYPE::kObject) {
					continue;
				}
				const auto entry = static_cast<RE::PipboyObject*>(element);
				const auto text = Member<RE::BSFixedStringCS>(*entry, "text");
				const auto type = Member<std::uint32_t>(*entry, "damageType");
				const auto value = Member<float>(*entry, "value");
				if (text && type && value && value->m_value > 0.0f && std::string_view{ text->m_value } == "$dr") {
					if (const auto label = ResistanceLabel(type->m_value)) {
						text->m_value = label;
					} else if (type->m_value == ENERGY) {
						value->m_value = std::max(value->m_value - a_electric, 0.0f);
					}
				}
			}
		}

		// What the game uses for a melee weapon's speed. It destroys the value itself, as by-value arguments are.
		static RE::PipboyObject* AddTextRow(RE::PipboyInventoryData* a_this, const RE::BSFixedStringCS& a_label, RE::BSFixedStringCS a_value, RE::PipboyArray* a_list)
		{
			using func_t = decltype(&AddTextRow);
			static const REL::Relocation<func_t> func{ REL::ID(34213) };
			return func(a_this, a_label, a_value, a_list);
		}

		static inline decltype(&Hook) original{ nullptr };
	};

	// Containers, vendors, workbenches and cooking stations hand the rows straight to the menu.
	struct MenuCard
	{
		using Compared = RE::BSScrapArray<RE::BSTTuple<const RE::BGSInventoryItem*, std::uint32_t>>;

		static void Hook(Scaleform::GFx::Value& a_target, const RE::BGSInventoryItem& a_item, std::uint32_t a_stackID, const Compared& a_compared, bool a_compareArmorWeightAndValue)
		{
			Fill(a_target, a_item, a_stackID, a_compared, a_compareArmorWeightAndValue, false);
		}

		static void WorkbenchHook(Scaleform::GFx::Value& a_target, const RE::BGSInventoryItem& a_item, std::uint32_t a_stackID, const Compared& a_compared, bool a_compareArmorWeightAndValue)
		{
			Fill(a_target, a_item, a_stackID, a_compared, a_compareArmorWeightAndValue, true);
		}

		static void Fill(Scaleform::GFx::Value& a_target, const RE::BGSInventoryItem& a_item, std::uint32_t a_stackID, const Compared& a_compared, bool a_compareArmorWeightAndValue, bool a_atWorkbench)
		{
			original(a_target, a_item, a_stackID, a_compared, a_compareArmorWeightAndValue);

			const auto instance = a_item.GetInstanceData(a_stackID);
			const auto electric = Electric(a_item.object, instance);
			const auto rows = CardRowsFor(a_item.object, instance, electric, a_atWorkbench);
			if (rows.empty() && !thresholds) {
				return;
			}
			// The target is the list of rows or the object that holds it, as in the original.
			Scaleform::GFx::Value list;
			if (a_target.IsArray()) {
				list = a_target;
			} else if (a_target.IsObject()) {
				a_target.GetMember("ItemCardInfoList", &list);
			}
			if (list.IsArray()) {
				if (thresholds) {
					SplitResistances(list, electric, WornElectric(a_item.object, a_compared));
				}
				for (const auto& row : rows) {
					RE::InventoryUserUIUtils::AddItemCardInfoEntry(list, row.label.c_str(), row.value.c_str());
				}
			}
		}

		// What the game compares armor with: everything worn in the same place.
		static float WornElectric(const RE::TESBoundObject* a_object, const Compared& a_compared)
		{
			const auto armor = a_object ? a_object->As<RE::TESObjectARMO>() : nullptr;
			float      sum = 0.0f;
			if (armor) {
				for (const auto& entry : a_compared) {
					const auto item = entry.first;
					const auto worn = item && item->object ? item->object->As<RE::TESObjectARMO>() : nullptr;
					if (worn && RE::PipboyInventoryUtils::DoSlotsOverlap(armor, worn)) {
						sum += Electric(worn, item->GetInstanceData(entry.second));
					}
				}
			}
			return sum;
		}

		static void SplitResistances(const Scaleform::GFx::Value& a_list, float a_electric, float a_wornElectric)
		{
			for (std::uint32_t i = 0; i < a_list.GetArraySize(); ++i) {
				Scaleform::GFx::Value entry;
				Scaleform::GFx::Value text;
				Scaleform::GFx::Value type;
				Scaleform::GFx::Value value;
				if (!a_list.GetElement(i, &entry) || !entry.IsObject() || !entry.GetMember("text", &text) || !text.IsString() || std::string_view{ text.GetString() } != "$dr") {
					continue;
				}
				if (!entry.GetMember("value", &value) || !value.IsNumber() || !entry.GetMember("damageType", &type)) {
					continue;
				}
				const auto number = type.IsUInt() ? type.GetUInt() : type.IsInt() ? static_cast<std::uint32_t>(type.GetInt()) :
				                                                 type.IsNumber()  ? static_cast<std::uint32_t>(type.GetNumber()) :
				                                                                    0;
				if (const auto label = ResistanceLabel(number)) {
					// The game lists every type, and the menu hides a "$dr" row of 0 but not a row of its own.
					if (value.GetNumber() > 0.0) {
						entry.SetMember("text", label);
					}
				} else if (number == ENERGY && (a_electric > 0.0f || a_wornElectric > 0.0f)) {
					entry.SetMember("value", std::max(value.GetNumber() - a_electric, 0.0));
					if (Scaleform::GFx::Value difference; entry.GetMember("difference", &difference) && difference.IsNumber()) {
						entry.SetMember("difference", difference.GetNumber() - (a_electric - a_wornElectric));
					}
				}
			}
		}

		static inline decltype(&Hook) original{ nullptr };
	};

	// CombatFormulas::GetWeaponDisplayRateOfFire, the fire rate on cards and in item lists. The menus work out DPS from it.
	// The game makes it shots per second times 10. "Fire Rate Shows RPM" replaces the function to make it times 60, and its
	// menus expect that. So this corrects the result by a ratio and leaves the unit to whichever function is there.
	struct DisplayedFireRate
	{
		// The rate of automatic fire in shots per second, from the gun's own firing animation. 0 for other weapons.
		static float Automatic(const RE::TESObjectWEAP& a_gun, const RE::TESObjectWEAP::InstanceData& a_data)
		{
			using Flag = RE::WEAPON_FLAGS;
			// The game counts these by their reload or bolt instead.
			const bool oneByOne = a_data.ammoCapacity == 1 || a_data.flags.any(Flag::kChargingReload, Flag::kBoltAction);
			// A gun's fire rate is its own, and receivers only enable fire modes. So it stays the same with a semi-auto
			// receiver, and when SelectFire clears the flag.
			const bool automatic = a_data.flags.any(Flag::kAutomatic) || automaticGuns.Contains(a_gun.GetFormID());
			if (a_data.type.get() != RE::WEAPON_TYPE::kGun || !automatic || oneByOne || !(a_data.speed > 0.0f)) {
				return 0.0f;
			}
			return fireRates.Of(a_gun.GetFormID()) * a_data.speed;
		}

		// What the game assumes, in shots per second.
		static float Assumed(const RE::TESObjectWEAP* a_gun, const RE::TESObjectWEAP::InstanceData* a_instance)
		{
			static REL::Relocation<decltype(&Assumed)> shotsPerSecond{ REL::ID(752116) };
			return shotsPerSecond(a_gun, a_instance);
		}

		static float Hook(const RE::TESObjectWEAP* a_gun, const RE::TESObjectWEAP::InstanceData* a_instance)
		{
			const float shown = original(a_gun, a_instance);
			const float actual = a_gun ? Automatic(*a_gun, a_instance ? *a_instance : a_gun->weaponData) : 0.0f;
			if (!(actual > 0.0f)) {
				return shown;
			}
			// The game divides 20 shots by the length of the firing animation. It looks that up for each combination
			// of parts, and when it finds none it keeps the length meant for semi-auto, so the rate is 3.3 times too high.
			// For semi-auto it divides one shot by the attack time in the gun's record. Both come from this one function.
			const float assumed = Assumed(a_gun, a_instance);
			return assumed > 0.0f ? shown * (actual / assumed) : shown;
		}

		static inline decltype(&Hook) original{ nullptr };
	};

	// Every description in the game is read through here: weapon and armor mods, legendary effects, perks, chems, messages.
	struct Description
	{
		static void Hook(RE::TESDescription* a_this, RE::BSString& a_text, const RE::TESForm* a_form)
		{
			original(a_this, a_text, a_form);

			if (!thresholds || !a_text.c_str()) {
				return;
			}
			const std::string text{ a_text.c_str() };
			if (const auto reworded = Wording::Reword(text); reworded != text) {
				a_text.Set(reworded.c_str(), 0);
			}
		}

		static inline decltype(&Hook) original{ nullptr };
	};

	// The description of an attachment at a workbench. The menu shows it for the selected one, and FallUI also in the list.
	struct AttachmentDescription
	{
		static void Hook(RE::TESDescription* a_this, RE::BSString& a_text, const RE::TESForm* a_form)
		{
			original(a_this, a_text, a_form);

			// Both callers pass the description inside an attachment.
			const auto mod = static_cast<RE::BGSMod::Attachment::Mod*>(a_this);
			const auto credit = mod ? credits.Find(mod->GetFormID()) : nullptr;
			if (!credit || !ShowCredits() || IsEmptySlot(*mod)) {
				return;
			}
			const auto text = a_text.c_str();
			a_text.Set(WithAuthor(text ? text : "", credit->shortAuthor).c_str(), 0);
		}

		// The choice that takes an attachment off, such as "No Muzzle". Nobody needs credit for that.
		static bool IsEmptySlot(RE::BGSMod::Attachment::Mod& a_mod)
		{
			const auto defaults = RE::BGSDefaultObjectManager::GetSingleton();
			const auto keyword = defaults ? defaults->GetDefaultObject<RE::BGSKeyword>(RE::DEFAULT_OBJECT::kKeywordnullptrMOD) : nullptr;
			if (keyword && a_mod.filterKeywords.HasKeyword(keyword)) {
				return true;
			}
			const auto name = a_mod.GetFullName();
			return name && MeansNothing(name);
		}

		static inline decltype(&Hook) original{ nullptr };
	};

	// Replaces one call, or a jump that ends a function, and keeps where it went.
	template <class F>
	void Redirect(REL::ID a_function, std::ptrdiff_t a_offset, F* a_hook, F*& a_original)
	{
		const auto source = a_function.address() + a_offset;
		const auto opcode = *reinterpret_cast<const std::uint8_t*>(source);
		auto&      trampoline = REL::GetTrampoline();
		if (opcode == 0xE8) {
			a_original = reinterpret_cast<F*>(trampoline.write_call<5>(source, a_hook));
		} else if (opcode == 0xE9) {
			a_original = reinterpret_cast<F*>(trampoline.write_jmp<5>(source, a_hook));
		} else {
			REX::ERROR("no call at {:X}, so some texts stay as they were", source);
		}
	}

	// The same, but only if the call goes to a_target. A call that goes anywhere else is not the one we expect and stays
	// as it is.
	template <class F>
	bool RedirectFrom(REL::ID a_target, REL::ID a_function, std::ptrdiff_t a_offset, F* a_hook, F*& a_original)
	{
		const auto   source = a_function.address() + a_offset;
		const auto   opcode = *reinterpret_cast<const std::uint8_t*>(source);
		std::int32_t distance = 0;
		std::memcpy(&distance, reinterpret_cast<const void*>(source + 1), sizeof(distance));
		if ((opcode != 0xE8 && opcode != 0xE9) || source + 5 + distance != a_target.address()) {
			return false;
		}
		Redirect(a_function, a_offset, a_hook, a_original);
		return true;
	}

	void RedirectFireRate(REL::ID a_function, std::ptrdiff_t a_offset)
	{
		if (RedirectFrom(REL::ID(1403591), a_function, a_offset, DisplayedFireRate::Hook, DisplayedFireRate::original)) {
			++fireRateCalls;
		} else {
			REX::ERROR("the call at {:X} doesn't go to the fire rate, so it is not corrected there", a_function.address() + a_offset);
		}
	}

	void RedirectAttachmentDescription(REL::ID a_function, std::ptrdiff_t a_offset)
	{
		if (RedirectFrom(REL::ID(523613), a_function, a_offset, AttachmentDescription::Hook, AttachmentDescription::original)) {
			++attachmentCalls;
		} else {
			REX::ERROR("the call at {:X} doesn't read a description, so attachments show no author there", a_function.address() + a_offset);
		}
	}

	void InstallHooks()
	{
		// Every caller of the two functions that fill a card, checked against the 1.10.163 disassembly.
		Redirect(REL::ID(482276), 0x5A3, PipboyCard::Hook, PipboyCard::original);  // an item enters the Pip-Boy
		Redirect(REL::ID(892255), 0x412, PipboyCard::Hook, PipboyCard::original);  // its card is refreshed
		Redirect(REL::ID(223535), 0xA8, MenuCard::Hook, MenuCard::original);       // containers and vendors
		Redirect(REL::ID(579386), 0x240, MenuCard::WorkbenchHook, MenuCard::original);  // workbenches
		Redirect(REL::ID(1053915), 0xE9, MenuCard::Hook, MenuCard::original);      // cooking stations
		// TESDescription::GetDescription does its work in one call, so this covers all of its callers.
		Redirect(REL::ID(523613), 0x48, Description::Hook, Description::original);
		// Where a workbench lists attachments. Both read the text with the function above, so it is reworded first.
		RedirectAttachmentDescription(REL::ID(293438), 0x3B1);   // those that can be built
		RedirectAttachmentDescription(REL::ID(1168141), 0x3D5);  // loose ones in the inventory
		// Every caller of GetWeaponDisplayRateOfFire. The function itself is left alone, because other mods replace it.
		RedirectFireRate(REL::ID(475551), 0x83F);   // the card in the other menus
		RedirectFireRate(REL::ID(475551), 0x857);   // the worn gun it is compared with
		RedirectFireRate(REL::ID(131710), 0x1B7);   // an item in a list
		RedirectFireRate(REL::ID(131710), 0x228);   // the worn gun it is compared with
		RedirectFireRate(REL::ID(313833), 0x38);    // sorting
		RedirectFireRate(REL::ID(1363751), 0x38);   // sorting
		RedirectFireRate(REL::ID(854843), 0x3AA);   // a single value of an item
		RedirectFireRate(REL::ID(54211), 0x4E9);    // the card in the Pip-Boy
	}

	const RE::BGSListForm* FindList(const wchar_t* a_dll, std::string_view a_plugin)
	{
		// Without its DLL a list has no effect, and the card must not claim one.
		const auto data = RE::TESDataHandler::GetSingleton();
		const auto list = data && REX::W32::GetModuleHandleW(a_dll) ? data->LookupForm<RE::BGSListForm>(0x800, a_plugin) : nullptr;
		if (!list) {
			REX::WARN("{} or its DLL is missing, so its rows are not shown", a_plugin);
		}
		return list;
	}

	// The layout AmmoModifiers reads: a global, then the ammo it applies to.
	void LoadTiers(const RE::BGSListForm& a_tiers)
	{
		for (const auto form : a_tiers.arrayOfForms) {
			const auto list = form ? form->As<RE::BGSListForm>() : nullptr;
			const auto first = list && !list->arrayOfForms.empty() ? list->arrayOfForms[0] : nullptr;
			const auto pierce = first ? first->As<RE::TESGlobal>() : nullptr;
			if (!pierce) {
				continue;  // AmmoModifiers skips it too, and logs why
			}
			for (std::uint32_t i = 1; i < list->arrayOfForms.size(); ++i) {
				pierceByAmmo.try_emplace(list->arrayOfForms[i], pierce);
			}
		}
	}

	// The interface's own labels, "$dr" on the item card among them. They sit in a table the menus look up.
	void RewordLabels()
	{
		const auto manager = RE::BSScaleformManager::GetSingleton();
		const auto translator = manager && manager->loader ? manager->GetTranslator() : nullptr;
		if (!translator) {
			REX::WARN("the interface texts are not loaded, so the item card still says resistance");
			return;
		}
		std::size_t count = 0;
		for (auto& entry : translator->translator.translationMap) {
			const std::wstring_view key{ entry.first };
			if (key == L"$dr") {
				entry.second = std::wstring_view{ L"DMG Threshold" };
				++count;
			} else if (key == L"$Damage Resistance") {
				entry.second = std::wstring_view{ L"Damage Threshold" };
				++count;
			}
		}
		REX::INFO("{} interface labels reworded", count);
	}

	bool RewordString(RE::BGSLocalizedString& a_string)
	{
		const std::string text{ a_string.QString() };
		const auto        reworded = Wording::Reword(text);
		if (reworded == text) {
			return false;
		}
		a_string = std::string_view{ reworded };
		return true;
	}

	// Where the game keeps a stat's abbreviation. CommonLibF4 declares it at 0x1A0, past the end of the game's object, and
	// reading it there crashed 0.3.0. So the offset comes from the game's own accessor, "add rcx, <offset>".
	std::optional<std::uint32_t> AbbreviationOffset()
	{
		constexpr std::array<std::uint8_t, 3> addRcx{ 0x48, 0x81, 0xC1 };
		constexpr std::uint32_t               known{ 0x160 };

		const auto    code = reinterpret_cast<const std::uint8_t*>(RE::ID::ActorValueInfo::QAbbreviation.address());
		std::uint32_t offset{ 0 };
		std::memcpy(&offset, code + addRcx.size(), sizeof(offset));
		if (!std::equal(addRcx.begin(), addRcx.end(), code) || offset != known) {
			return std::nullopt;
		}
		return offset;
	}

	// Names of effects and stats are kept in memory, so they are changed once. Nothing is written to a plugin or a save.
	void RewordNames(RE::TESDataHandler& a_data)
	{
		std::size_t count = 0;
		for (const auto effect : a_data.GetFormArray<RE::EffectSetting>()) {
			if (effect) {
				count += RewordString(effect->fullName);
				count += RewordString(effect->magicItemDescription);
			}
		}
		const auto abbreviation = AbbreviationOffset();
		if (!abbreviation) {
			REX::WARN("the game keeps stat abbreviations somewhere else than expected, so they still say resistance");
		}
		for (const auto stat : a_data.GetFormArray<RE::ActorValueInfo>()) {
			if (stat) {
				count += RewordString(stat->fullName);
				if (abbreviation) {
					count += RewordString(*reinterpret_cast<RE::BGSLocalizedString*>(reinterpret_cast<std::uintptr_t>(stat) + *abbreviation));
				}
			}
		}
		REX::INFO("{} effect and stat names reworded", count);
	}

	// The form ID that record 0 of a plugin has, or nothing if it isn't loaded.
	std::optional<std::uint32_t> FirstID(RE::TESDataHandler& a_data, const std::string& a_plugin)
	{
		const auto mod = a_data.LookupModByName(a_plugin);
		if (!mod || !mod->IsActive()) {
			return std::nullopt;
		}
		return a_data.LookupFormID(0, a_plugin);
	}

	void LoadFireRates(RE::TESDataHandler& a_data)
	{
		std::ifstream file(FireRate::FILE_PATH);
		if (!file) {
			REX::WARN("{} is missing, so every automatic gun counts as a standard one", FireRate::FILE_PATH);
			return;
		}
		fireRates.Load(file, [&a_data](const std::string& a_plugin) { return FirstID(a_data, a_plugin); });
		if (std::ifstream guns(FireRate::AUTOMATIC_GUNS_PATH); guns) {
			automaticGuns.Load(guns, [&a_data](const std::string& a_plugin) { return FirstID(a_data, a_plugin); });
			REX::INFO("{} guns show their automatic fire rate with any receiver", automaticGuns.Size());
		} else {
			REX::WARN("{} is missing, so a semi-auto receiver changes the fire rate shown", FireRate::AUTOMATIC_GUNS_PATH);
		}
		REX::INFO("fire rate known for {} automatic guns, corrected in {} of 8 places", fireRates.Size(), fireRateCalls);
	}

	void LoadCredits(RE::TESDataHandler& a_data)
	{
		std::ifstream file(ModCredits::FILE_PATH);
		if (!file) {
			REX::WARN("{} is missing, so mod authors are not shown", ModCredits::FILE_PATH);
			return;
		}
		const auto plugins = credits.Load(file, [&a_data](const std::string& a_plugin) { return FirstID(a_data, a_plugin); });
		REX::INFO("authors known for {} plugins of this load order, shown with attachments in {} of 2 places", plugins, attachmentCalls);
	}

	void Start()
	{
		if (const auto data = RE::TESDataHandler::GetSingleton(); data && REX::W32::GetModuleHandleW(L"DamageThreshold.dll")) {
			thresholds = true;
			RewordLabels();
			RewordNames(*data);
		} else {
			REX::WARN("DamageThreshold.dll is missing, so armor is still called resistance");
		}
		strengthNeeded = WeaponStrength::Request();
		if (!strengthNeeded) {
			REX::WARN("WeaponStrength.dll is missing, so its rows are not shown");
		}
		enduranceNeeded = DerivedStats::Request();
		if (!enduranceNeeded) {
			REX::WARN("DerivedStats.dll is missing or older than 0.3.0, so the Endurance that armor needs is not shown");
		}
		shotNoise = GunNoise::Request();
		if (!shotNoise) {
			REX::WARN("GunNoise.dll is missing or older than 0.2.0, so the noise of guns is not shown");
		}
		powerArmorWeapons = FindList(L"PowerArmorWeapons.dll", "PowerArmorWeapons.esp");
		if (const auto tiers = FindList(L"AmmoModifiers.dll", "AmmoModifiers.esp")) {
			LoadTiers(*tiers);
		}
		if (const auto data = RE::TESDataHandler::GetSingleton()) {
			LoadCredits(*data);
			LoadFireRates(*data);
		}
		REX::INFO("{} weapons need power armor, {} ammo types change armor", powerArmorWeapons ? powerArmorWeapons->arrayOfForms.size() : 0, pierceByAmmo.size());
	}

	void OnMessage(F4SE::MessagingInterface::Message* a_message)
	{
		if (static bool started = false; a_message->type == F4SE::MessagingInterface::kGameDataReady && a_message->data && !std::exchange(started, true)) {
			Start();
		}
	}
}

// See include/ItemCardRowsAPI.h.
extern "C" __declspec(dllexport) void ItemCardInfo_Rows(const RE::TESForm* a_item, const RE::TBO_InstanceData* a_instance, ItemCardRows::Add a_add, void* a_context)
{
	if (!a_item || !a_add) {
		return;
	}
	const auto object = a_item->IsWeapon() || a_item->Is(RE::ENUM_FORM_ID::kARMO) ? static_cast<const RE::TESBoundObject*>(a_item) : nullptr;
	for (const auto& row : RowsFor(a_item, a_instance, Electric(object, a_instance))) {
		a_add(a_context, row.label.c_str(), row.value.c_str());
	}
}

// See include/ItemCardRowsAPI.h.
extern "C" __declspec(dllexport) float ItemCardInfo_FireRate(const RE::TESForm* a_gun, const RE::TBO_InstanceData* a_instance)
{
	const auto gun = a_gun ? a_gun->As<RE::TESObjectWEAP>() : nullptr;
	if (!gun) {
		return 0.0f;
	}
	const auto  instance = static_cast<const RE::TESObjectWEAP::InstanceData*>(a_instance);
	const float actual = DisplayedFireRate::Automatic(*gun, instance ? *instance : gun->weaponData);
	return 60.0f * (actual > 0.0f ? actual : DisplayedFireRate::Assumed(gun, instance));
}

// F4SE 0.6.23 loads a plugin only if it exports F4SEPlugin_Query as well as F4SEPlugin_Load.
F4SE_PLUGIN_QUERY(const F4SE::QueryInterface* a_f4se, F4SE::PluginInfo* a_info)
{
	a_info->infoVersion = F4SE::PluginInfo::kVersion;
	a_info->name = "ItemCardInfo";
	a_info->version = 2;
	return !a_f4se->IsEditor() && a_f4se->RuntimeVersion() == F4SE::RUNTIME_1_10_163;
}

F4SE_PLUGIN_LOAD(const F4SE::LoadInterface* a_f4se)
{
	if (a_f4se->IsEditor() || a_f4se->RuntimeVersion() != F4SE::RUNTIME_1_10_163) {
		return false;
	}
	Startup::Init(a_f4se, { .trampoline = true, .trampolineSize = 384 });
	if (!F4SE::GetMessagingInterface()->RegisterListener(OnMessage)) {
		return false;
	}
	InstallHooks();
	return true;
}
