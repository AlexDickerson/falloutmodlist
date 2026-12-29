#include "Items.h"

#include "Json.h"

#include <ItemCardRowsAPI.h>
#include <ModCredits.h>

#include <fstream>
#include <set>

namespace
{
	using Items::HasType;

	ModCredits::Table authors;  // who made the mod an item comes from; filled once at the start

	// The rows Item Card Info adds to the game's cards, so that a new one shows up here as well. Null without it.
	ItemCardRows::Function extraRows{ nullptr };

	// The table and the switch belong to Item Card Info, so one switch covers its cards and this panel.
	void LoadCredits()
	{
		std::ifstream file(ModCredits::FILE_PATH);
		const auto    data = RE::TESDataHandler::GetSingleton();
		if (!file || !data) {
			REX::WARN("{} is missing, so mod authors are not shown", ModCredits::FILE_PATH);
			return;
		}
		const auto plugins = authors.Load(file, [data](const std::string& a_plugin) -> std::optional<std::uint32_t> {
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

	// The attachment that a loose part stands for, if it has a model. The item itself is a wooden crate.
	RE::BGSMod::Attachment::Mod* AttachmentOf(RE::TESBoundObject& a_object)
	{
		const auto item = a_object.As<RE::TESObjectMISC>();
		if (!item || !item->IsLooseMod()) {
			return nullptr;
		}
		RE::BSScrapArray<RE::BGSMod::Attachment::Mod*> mods;
		RE::BGSMod::Attachment::Mod::FindModsForLooseMod(item, mods);
		for (const auto mod : mods) {
			if (mod && mod->GetModel() && *mod->GetModel()) {
				return mod;
			}
		}
		return nullptr;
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

		const auto attachment = AttachmentOf(a_object);
		addModel(attachment ? attachment : BaseModel(a_object, a_player));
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
		a_json += std::format(",\"parts\":[{}],\"models\":[{}],\"swaps\":\"{}\"{}", names, models, swaps, attachment ? ",\"attachment\":true" : "");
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

	// A launcher's weapon and round often do nothing themselves. The explosion at the end does the harm.
	void AppendWeaponDamage(std::string& a_json, const RE::TESObjectWEAP::InstanceData& a_data)
	{
		// In this modlist most guns do 0 and the round carries the damage. The game adds the two.
		const float blast = Items::Blast(a_data);
		const float damage = a_data.attackDamage + (a_data.ammo ? a_data.ammo->data.damage : 0.0f) + blast;
		a_json += std::format(",\"damage\":{:.1f},\"blast\":{:.1f}", damage, blast);
	}

	void AppendStats(std::string& a_json, const RE::TESBoundObject& a_object, const RE::TBO_InstanceData* a_instance)
	{
		if (const auto weapon = a_object.As<RE::TESObjectWEAP>()) {
			const auto& data = a_instance ? *static_cast<const RE::TESObjectWEAP::InstanceData*>(a_instance) : weapon->weaponData;
			AppendWeaponDamage(a_json, data);
			a_json += std::format(",\"typed\":[{}],\"range\":{:.0f},\"magazine\":{},\"thrown\":{},\"gun\":{},\"pistol\":{},\"heavy\":{},\"ammo\":{}",
				TypeRows(data.damageTypes, false), data.maxRange, data.ammoCapacity, weapon->IsThrownWeapon(), weapon->IsGunWeapon(),
				HasType(*weapon, data, 0x0004A0A0), HasType(*weapon, data, 0x0004A0A3),
				JsonText(data.ammo ? RE::TESFullName::GetFullName(*data.ammo) : std::string_view{}));
		} else if (const auto armor = a_object.As<RE::TESObjectARMO>()) {
			const auto& data = a_instance ? *static_cast<const RE::TESObjectARMO::InstanceData*>(a_instance) : armor->armorData;
			a_json += std::format(",\"armor\":{},\"typed\":[{}],\"slots\":{}", data.rating, TypeRows(data.damageTypes, true), armor->bipedModelData.bipedObjectSlots);
		}
	}
}

namespace Items
{
	float BlastOf(const RE::BGSProjectile* a_projectile)
	{
		constexpr auto explodes = static_cast<std::uint32_t>(RE::BGSProjectile::BGSProjectileFlags::kExplosion);
		const auto     explosion = a_projectile && (a_projectile->data.flags & explodes) ? a_projectile->data.explosionType : nullptr;
		return explosion ? explosion->data.damage : 0.0f;
	}

	float Blast(const RE::TESObjectWEAP::InstanceData& a_data)
	{
		const auto own = a_data.rangedData ? a_data.rangedData->overrideProjectile : nullptr;
		return BlastOf(own ? own : a_data.ammo ? a_data.ammo->data.projectile : nullptr);
	}

	void Start()
	{
		LoadCredits();
		extraRows = ItemCardRows::Request();
		if (!extraRows) {
			REX::WARN("ItemCardInfo.dll is missing or older than 0.6.0, so its rows are not shown");
		}
	}

	bool HasType(const RE::TESObjectWEAP& a_weapon, const RE::TESObjectWEAP::InstanceData& a_data, RE::TESFormID a_keyword)
	{
		const RE::BGSKeywordForm* keywords = a_data.keywords ? a_data.keywords : &a_weapon;
		return keywords->HasKeywordID(a_keyword);
	}

	Writer::Writer(RE::PlayerCharacter& a_player) :
		player(a_player), credits(ShowCredits())
	{}

	std::string Writer::Describe(RE::BGSInventoryItem& a_item, std::uint32_t a_stackID, const RE::BGSInventoryItem::Stack& a_stack) const
	{
		const auto instance = a_item.GetInstanceData(a_stackID);
		const auto name = a_item.GetDisplayFullName(a_stackID);
		if (!a_item.object || !name || !*name || !a_item.object->GetPlayable(instance)) {
			return {};
		}
		auto out = std::format("\"name\":{},\"id\":\"{:08X}\",\"kind\":\"{}\",\"count\":{},\"weight\":{},\"value\":{},\"equipped\":{},\"quest\":{}",
			JsonText(name), a_item.object->GetFormID(), Kind(*a_item.object), a_stack.GetCount(),
			RE::TESWeightForm::GetFormWeight(a_item.object, instance), a_item.GetInventoryValue(a_stackID, true), a_stack.IsEquipped(), a_item.IsQuestObject(a_stackID));
		AppendCredit(out, *a_item.object);
		AppendStats(out, *a_item.object, instance);
		out += std::format(",\"extra\":[{}]", ExtraRows(*a_item.object, instance));
		AppendParts(out, *a_item.object, instance, a_stack.extra.get(), player);
		return out;
	}

	std::string DescribeRecord(const RE::TESBoundObject& a_object)
	{
		std::string typed;
		if (const auto weapon = a_object.As<RE::TESObjectWEAP>()) {
			typed = TypeRows(weapon->weaponData.damageTypes, false);
		} else if (const auto armor = a_object.As<RE::TESObjectARMO>()) {
			typed = TypeRows(armor->armorData.damageTypes, true);
		}
		auto out = std::format("\"typed\":[{}],\"extra\":[{}]", typed, ExtraRows(a_object, nullptr));
		if (const auto credit = ShowCredits() ? authors.Find(a_object.GetFormID()) : nullptr) {
			out += std::format(",\"author\":{}", JsonText(credit->author));
		}
		return out;
	}

	std::string Writer::Describe(RE::TESBoundObject& a_object) const
	{
		auto out = std::format("\"name\":{},\"id\":\"{:08X}\",\"kind\":\"{}\",\"count\":0,\"weight\":{},\"value\":{},\"equipped\":false,\"quest\":false",
			JsonText(RE::TESFullName::GetFullName(a_object)), a_object.GetFormID(), Kind(a_object),
			RE::TESWeightForm::GetFormWeight(&a_object, nullptr), RE::TESValueForm::GetFormValue(&a_object, nullptr));
		AppendCredit(out, a_object);
		AppendStats(out, a_object, nullptr);
		out += std::format(",\"extra\":[{}]", ExtraRows(a_object, nullptr));
		AppendParts(out, a_object, nullptr, nullptr, player);
		return out;
	}

	void Writer::AppendCredit(std::string& a_json, const RE::TESBoundObject& a_object) const
	{
		if (const auto credit = credits ? authors.Find(a_object.GetFormID()) : nullptr) {
			a_json += std::format(",\"mod\":{},\"author\":{}", JsonText(credit->mod), JsonText(credit->author));
		}
	}

	std::string AidEffects(std::span<const Row> a_rows, RE::PlayerCharacter& a_player)
	{
		using Flag = RE::EffectSetting::EffectSettingData::Flag;
		std::string                         out;
		std::set<const RE::TESBoundObject*> seen;
		for (const auto& row : a_rows) {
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
}
