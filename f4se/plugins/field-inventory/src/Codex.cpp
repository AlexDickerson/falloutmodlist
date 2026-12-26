#include "Codex.h"

#include "Json.h"

#include <algorithm>
#include <map>
#include <mutex>
#include <ranges>
#include <set>

namespace Codex
{
	namespace
	{
		using Mod = RE::BGSMod::Attachment::Mod;

		constexpr RE::TESFormID PLAYER{ 0x14 };
		constexpr RE::TESFormID HUMAN{ 0x13746 };

		// Events arrive on any thread.
		std::mutex                             lock;
		std::map<RE::TESFormID, std::uint32_t> kills;  // by the NPC or leveled list that was placed
		std::set<RE::TESFormID>                found;

		bool HasPage(const RE::TESForm& a_form)
		{
			return a_form.Is(RE::ENUM_FORM_ID::kWEAP) || a_form.Is(RE::ENUM_FORM_ID::kARMO) || a_form.Is(RE::ENUM_FORM_ID::kAMMO);
		}

		bool Temporary(const RE::TESForm* a_form)
		{
			return !a_form || a_form->GetFormID() >= 0xFF000000;
		}

		// The game makes a new NPC record for each one that comes from a list, and that one means nothing later. So this
		// is the record it was made from.
		const RE::TESForm* Origin(const RE::TESObjectREFR& a_actor)
		{
			const RE::TESForm* base = a_actor.GetObjectReference();
			if (!Temporary(base)) {
				return base;
			}
			if (const auto made = a_actor.extraList ? a_actor.extraList->GetByType<RE::ExtraLeveledCreature>() : nullptr) {
				if (!Temporary(made->originalBase)) {
					return made->originalBase;
				}
				for (const auto from : made->templates) {
					if (!Temporary(from)) {
						return from;
					}
				}
			}
			return nullptr;
		}

		class DeathSink : public RE::BSTEventSink<RE::TESDeathEvent>
		{
			RE::BSEventNotifyControl ProcessEvent(const RE::TESDeathEvent& a_event, RE::BSTEventSource<RE::TESDeathEvent>*) override
			{
				// It comes twice, when they start to die and when they are dead.
				if (a_event.dead && a_event.actorDying && a_event.actorKiller && a_event.actorKiller->GetFormID() == PLAYER) {
					if (const auto origin = Origin(*a_event.actorDying)) {
						const std::scoped_lock hold{ lock };
						++kills[origin->GetFormID()];
						REX::INFO("codex: killed {:08X}", origin->GetFormID());
					} else {
						REX::INFO("codex: killed someone the game keeps no origin of");
					}
				}
				return RE::BSEventNotifyControl::kContinue;
			}
		};

		class ItemSink : public RE::BSTEventSink<RE::TESContainerChangedEvent>
		{
			RE::BSEventNotifyControl ProcessEvent(const RE::TESContainerChangedEvent& a_event, RE::BSTEventSource<RE::TESContainerChangedEvent>*) override
			{
				if (a_event.newContainerFormID == PLAYER && a_event.baseObjectFormID < 0xFF000000) {
					const auto form = RE::TESForm::GetFormByID(a_event.baseObjectFormID);
					if (form && HasPage(*form)) {
						const std::scoped_lock hold{ lock };
						found.insert(form->GetFormID());
					}
				}
				return RE::BSEventNotifyControl::kContinue;
			}
		};

		// Empty if the record is in no plugin.
		std::string Key(RE::TESFormID a_id)
		{
			const auto form = RE::TESForm::GetFormByID(a_id);
			const auto file = form ? form->GetFile(0) : nullptr;
			if (!file) {
				return {};
			}
			std::string name{ file->GetFilename() };
			std::ranges::transform(name, name.begin(), [](unsigned char a_char) { return static_cast<char>(a_char >= 'A' && a_char <= 'Z' ? a_char + 32 : a_char); });
			return std::format("{}|{:06X}", name, form->GetLocalFormID());
		}

		void AddModel(Model& a_out, RE::TESModel* a_model)
		{
			const auto file = a_model ? a_model->GetModel() : nullptr;
			if (!file || !*file) {
				return;
			}
			a_out.files.emplace_back(file);
			const auto own = a_model->GetAsModelMaterialSwap();
			if (own && own->swapForm) {
				a_out.swaps.push_back(own->swapForm->GetFormID());
			}
		}

		bool FitsHumans(const RE::TESObjectARMA& a_addon)
		{
			const auto human = [](const RE::TESRace* a_race) { return a_race && a_race->GetFormID() == HUMAN; };
			return human(a_addon.GetFormRace()) || std::ranges::any_of(a_addon.additionalRaces, human);
		}

		void Wear(Model& a_out, RE::TESObjectARMO& a_armor, std::uint32_t& a_covered)
		{
			const auto same = [&](const auto& a_entry) { return a_entry.index == a_armor.armorData.index; };
			const bool indexed = std::ranges::any_of(a_armor.modelArray, same);
			const bool human = std::ranges::any_of(a_armor.modelArray, [](const auto& a_entry) { return a_entry.armorAddon && FitsHumans(*a_entry.armorAddon); });
			auto       covered = a_covered | a_armor.bipedModelData.bipedObjectSlots;
			for (const auto& entry : a_armor.modelArray) {
				const auto addon = entry.armorAddon;
				if (!addon || (indexed && !same(entry)) || (human && !FitsHumans(*addon)) || (addon->bipedModelData.bipedObjectSlots & a_covered)) {
					continue;
				}
				covered |= addon->bipedModelData.bipedObjectSlots;
				AddModel(a_out, &addon->bipedModel[0]);
			}
			a_covered = covered;
		}

		const RE::BGSMod::Template::Item* StandardItem(const RE::TESObjectWEAP& a_weapon)
		{
			const auto& all = a_weapon.objectTemplate.items;
			for (const auto item : all) {
				if (item && item->isDefault) {
					return item;
				}
			}
			return all.empty() ? nullptr : all[0];
		}
	}

	void Start()
	{
		static DeathSink deaths;
		static ItemSink  items;
		RE::TESDeathEvent::GetEventSource()->RegisterSink(&deaths);
		RE::TESContainerChangedEvent::GetEventSource()->RegisterSink(&items);
	}

	void Clear()
	{
		const std::scoped_lock hold{ lock };
		kills.clear();
		found.clear();
	}

	void Save(const F4SE::SerializationInterface* a_save)
	{
		const std::scoped_lock hold{ lock };
		if (!a_save->OpenRecord(RECORD, VERSION)) {
			REX::ERROR("could not save the codex");
			return;
		}
		a_save->WriteRecordData(static_cast<std::uint32_t>(kills.size()));
		for (const auto& [form, count] : kills) {
			a_save->WriteRecordData(form);
			a_save->WriteRecordData(count);
		}
		a_save->WriteRecordData(static_cast<std::uint32_t>(found.size()));
		for (const auto form : found) {
			a_save->WriteRecordData(form);
		}
	}

	void Load(const F4SE::SerializationInterface* a_save)
	{
		const std::scoped_lock hold{ lock };
		const auto             read = [&](std::uint32_t& a_out) { return a_save->ReadRecordData(a_out) == sizeof(a_out); };

		std::uint32_t count = 0;
		if (!read(count)) {
			return;
		}
		// The load order may have changed since the save. What is gone from it is forgotten.
		for (std::uint32_t i = 0; i < count; ++i) {
			std::uint32_t form = 0, times = 0;
			if (!read(form) || !read(times)) {
				REX::ERROR("the saved codex is cut off");
				return;
			}
			if (const auto now = a_save->ResolveFormID(form)) {
				kills[*now] += times;
			}
		}
		if (!read(count)) {
			return;
		}
		for (std::uint32_t i = 0; i < count; ++i) {
			std::uint32_t form = 0;
			if (!read(form)) {
				REX::ERROR("the saved codex is cut off");
				return;
			}
			if (const auto now = a_save->ResolveFormID(form)) {
				found.insert(*now);
			}
		}
		REX::INFO("codex: loaded kills of {} kinds and {} items", kills.size(), found.size());
	}

	std::string Progress(RE::PlayerCharacter& a_player)
	{
		std::map<RE::TESFormID, std::uint32_t> carried;
		if (const auto inventory = a_player.inventoryList) {
			const RE::BSAutoReadLock hold{ inventory->rwLock };
			for (const auto& item : inventory->data) {
				if (item.object && HasPage(*item.object) && item.object->GetFormID() < 0xFF000000) {
					carried[item.object->GetFormID()] += item.GetCount();
				}
			}
		}

		const std::scoped_lock hold{ lock };
		for (const auto& [form, count] : carried) {
			if (count) {
				found.insert(form);
			}
		}
		const auto list = [](const auto& a_forms, auto a_write) {
			std::string out;
			for (const auto& entry : a_forms) {
				a_write(out, entry);
			}
			return out;
		};
		const auto counted = [](std::string& a_out, const std::pair<const RE::TESFormID, std::uint32_t>& a_entry) {
			if (const auto key = Key(a_entry.first); !key.empty() && a_entry.second) {
				a_out += std::format("{}{}:{}", a_out.empty() ? "" : ",", JsonText(key), a_entry.second);
			}
		};
		return std::format("\"kills\":{{{}}},\"carried\":{{{}}},\"found\":[{}]", list(kills, counted), list(carried, counted), list(found, [](std::string& a_out, RE::TESFormID a_form) {
			if (const auto key = Key(a_form); !key.empty()) {
				a_out += (a_out.empty() ? "" : ",") + JsonText(key);
			}
		}));
	}

	RE::TESForm* Find(std::string_view a_key)
	{
		const auto split = a_key.find('|');
		const auto data = RE::TESDataHandler::GetSingleton();
		if (split == a_key.npos || !data) {
			return nullptr;
		}
		const auto    digits = a_key.substr(split + 1);
		std::uint32_t id = 0;
		const auto [end, error] = std::from_chars(digits.data(), digits.data() + digits.size(), id, 16);
		return error == std::errc{} && end == digits.data() + digits.size() ? data->LookupForm(id, a_key.substr(0, split)) : nullptr;
	}

	std::vector<const Mod*> StandardParts(const RE::TESObjectWEAP& a_weapon)
	{
		std::vector<const Mod*> out;
		if (const auto item = StandardItem(a_weapon)) {
			RE::BGSMod::Container::Data data{};
			item->GetData(&data);
			for (std::uint32_t i = 0; data.attachments && i < data.attachmentCount; ++i) {
				if (const auto mod = data.attachments[i].mod) {
					out.push_back(mod);
				}
			}
		}
		return out;
	}

	Model GunModel(RE::TESObjectWEAP& a_weapon)
	{
		Model out;
		AddModel(out, &a_weapon);
		for (const auto part : StandardParts(a_weapon)) {
			AddModel(out, const_cast<Mod*>(part));
		}
		return out;
	}

	Model ItemModel(RE::TESAmmo& a_ammo)
	{
		Model out;
		AddModel(out, &a_ammo);
		return out;
	}

	float Pierce(const RE::TESAmmo& a_ammo)
	{
		// A list of tiers. Each is a list too, with the number first and then its rounds.
		static const auto tiers = [] {
			const auto data = RE::TESDataHandler::GetSingleton();
			return data ? data->LookupForm<RE::BGSListForm>(0x800, "AmmoModifiers.esp") : nullptr;
		}();
		if (tiers) {
			for (const auto form : tiers->arrayOfForms) {
				const auto tier = form ? form->As<RE::BGSListForm>() : nullptr;
				const auto pierce = tier && !tier->arrayOfForms.empty() && tier->arrayOfForms[0] ? tier->arrayOfForms[0]->As<RE::TESGlobal>() : nullptr;
				if (pierce && tier->ContainsItem(&a_ammo)) {
					return pierce->value;
				}
			}
		}
		return 0.0f;
	}

	Model WornModel(std::string_view a_keys)
	{
		Model         out;
		std::uint32_t covered = 0;
		for (const auto piece : std::views::split(a_keys, ';')) {
			const std::string_view key{ piece.begin(), piece.end() };
			if (key.ends_with(".nif")) {
				out.files.emplace_back(key);
				continue;
			}
			const auto form = Find(key);
			if (const auto armor = form ? form->As<RE::TESObjectARMO>() : nullptr) {
				Wear(out, *armor, covered);
			}
		}
		return out;
	}

	GunNumbers Numbers(const RE::TESObjectWEAP& a_weapon)
	{
		using Property = RE::BGSMod::Property::WEAPON;
		using Op = RE::BGSMod::Property::OP;

		const auto& own = a_weapon.weaponData;
		GunNumbers  out{ static_cast<float>(own.attackDamage), own.speed, own.weight, own.ammoCapacity, own.rangedData ? own.rangedData->numProjectiles : 1 };

		// A part sets a value, multiplies the gun's own by 1 plus its number, or adds to it.
		const auto change = [](auto& a_value, float a_own, Op a_op, float a_number) {
			const auto now = a_op == Op::kSet ? a_number : static_cast<float>(a_value) + (a_op == Op::kMul ? a_own * a_number : a_number);
			a_value = static_cast<std::remove_reference_t<decltype(a_value)>>(now);
		};
		for (const auto part : StandardParts(a_weapon)) {
			RE::BGSMod::Container::Data data{};
			part->RE::BGSMod::Container::GetData(&data);
			for (std::uint32_t i = 0; data.propertyMods && i < data.propertyModCount; ++i) {
				const auto& mod = data.propertyMods[i];
				const auto  number = mod.type == RE::BGSMod::Property::TYPE::kFloat ? mod.data.mm.min.f : static_cast<float>(mod.data.mm.min.i);
				switch (static_cast<Property>(mod.target)) {
				case Property::kAttackDamage:
					change(out.damage, own.attackDamage, mod.op, number);
					break;
				case Property::kSpeed:
					change(out.speed, own.speed, mod.op, number);
					break;
				case Property::kWeight:
					change(out.weight, own.weight, mod.op, number);
					break;
				case Property::kAmmoCapacity:
					change(out.magazine, own.ammoCapacity, mod.op, number);
					break;
				case Property::kNumProjectiles:
					change(out.pellets, static_cast<float>(out.pellets), mod.op, number);
					break;
				default:
					break;
				}
			}
		}
		out.pellets = std::max(out.pellets, 1);
		return out;
	}
}
