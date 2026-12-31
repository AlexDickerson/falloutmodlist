#include "Codex.h"

#include "Items.h"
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
		constexpr RE::TESFormID POWER_ARMOR{ 0x4D8A1 };
		constexpr std::uint32_t HEAD{ 1 << 2 };  // body slot 32

		// Events arrive on any thread.
		std::mutex                             lock;
		// Who was killed: the NPC or leveled list that was placed, and the NPC their body comes from, or 0. A list can hold
		// several creatures, and then only the second one tells which it was.
		using Who = std::pair<RE::TESFormID, RE::TESFormID>;
		std::map<Who, std::uint32_t>           kills;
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
		// is what it was made from.
		Who Origin(const RE::TESObjectREFR& a_actor)
		{
			const RE::TESForm* base = a_actor.GetObjectReference();
			const auto         made = a_actor.extraList ? a_actor.extraList->GetByType<RE::ExtraLeveledCreature>() : nullptr;
			if (Temporary(base)) {
				base = made ? made->originalBase : nullptr;
			}
			const RE::TESForm* body = made ? made->templates[0] : nullptr;
			return { Temporary(base) ? 0 : base->GetFormID(), Temporary(body) ? 0 : body->GetFormID() };
		}

		class DeathSink : public RE::BSTEventSink<RE::TESDeathEvent>
		{
			RE::BSEventNotifyControl ProcessEvent(const RE::TESDeathEvent& a_event, RE::BSTEventSource<RE::TESDeathEvent>*) override
			{
				// It comes twice, when they start to die and when they are dead.
				if (a_event.dead && a_event.actorDying && a_event.actorKiller && a_event.actorKiller->GetFormID() == PLAYER) {
					const auto who = Origin(*a_event.actorDying);
					REX::INFO("codex: killed {:08X}, body from {:08X}", who.first, who.second);
					if (who != Who{}) {
						const std::scoped_lock hold{ lock };
						++kills[who];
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

		struct Model
		{
			std::vector<std::string>   files;
			std::vector<RE::TESFormID> swaps;           // material swap records, a later one wins
			bool                       built{ false };  // a robot: its skeleton first, then its parts
		};

		struct GunNumbers
		{
			float        damage;  // without what the round adds
			float        speed;
			float        weight;
			std::int32_t magazine;
			std::int32_t pellets;
		};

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
			// Light, medium and heavy versions of a piece have numbers. The item has one of them, or else the lowest counts.
			auto size = a_armor.armorData.index;
			if (!a_armor.modelArray.empty() && std::ranges::none_of(a_armor.modelArray, [&](const auto& a_entry) { return a_entry.index == size; })) {
				size = std::ranges::min(a_armor.modelArray, {}, [](const auto& a_entry) { return a_entry.index; }).index;
			}
			const bool human = std::ranges::any_of(a_armor.modelArray, [](const auto& a_entry) { return a_entry.armorAddon && FitsHumans(*a_entry.armorAddon); });
			auto       covered = a_covered | a_armor.bipedModelData.bipedObjectSlots;
			for (const auto& entry : a_armor.modelArray) {
				const auto addon = entry.armorAddon;
				if (!addon || entry.index != size || (human && !FitsHumans(*addon)) || (addon->bipedModelData.bipedObjectSlots & a_covered)) {
					continue;
				}
				covered |= addon->bipedModelData.bipedObjectSlots;
				AddModel(a_out, &addon->bipedModel[0]);
			}
			a_covered = covered;
		}

		// The face that the race starts with, its eyes and mouth, and the back of the head. Skin records leave them out.
		void AddHead(Model& a_out, const RE::TESRace& a_race)
		{
			const auto face = a_race.faceRelatedData[0];
			const auto add = [&](auto&& a_self, RE::BGSHeadPart* a_part, int a_depth) -> void {
				if (!a_part || a_depth > 3 || a_part->type == RE::BGSHeadPart::HeadPartType::kMeatcaps) {
					return;
				}
				AddModel(a_out, a_part);
				for (const auto extra : a_part->extraParts) {
					a_self(a_self, extra, a_depth + 1);
				}
			};
			if (face && face->headParts) {
				for (const auto part : *face->headParts) {
					add(add, part, 0);
				}
			}
		}

		const RE::BGSMod::Template::Item* StandardItem(const RE::BSTArray<RE::BGSMod::Template::Item*>& a_all)
		{
			for (const auto item : a_all) {
				if (item && item->isDefault) {
					return item;
				}
			}
			return a_all.empty() ? nullptr : a_all[0];
		}

		// Null if the plugin isn't in the load order.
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

		std::vector<const Mod*> Attached(const RE::BGSMod::Container& a_to)
		{
			std::vector<const Mod*>      out;
			RE::BGSMod::Container::Data data{};
			a_to.GetData(&data);
			for (std::uint32_t i = 0; data.attachments && i < data.attachmentCount; ++i) {
				if (const auto mod = data.attachments[i].mod) {
					out.push_back(mod);
				}
			}
			return out;
		}

		// The parts a gun has when the game makes one without choosing any.
		std::vector<const Mod*> StandardParts(const RE::TESObjectWEAP& a_weapon)
		{
			const auto item = StandardItem(a_weapon.objectTemplate.items);
			return item ? Attached(*item) : std::vector<const Mod*>{};
		}

		// The same for a robot or power armor. A part without a model can be a collection, of which the game takes one for
		// each place. The first one stands for it here.
		void AddParts(Model& a_out, const std::vector<const Mod*>& a_parts, int a_depth = 0)
		{
			std::set<std::uint16_t> filled;
			for (const auto part : a_parts) {
				if (a_depth > 0 && !filled.insert(part->attachPoint.keywordIndex).second) {
					continue;
				}
				const auto before = a_out.files.size();
				AddModel(a_out, const_cast<Mod*>(part));
				if (a_out.files.size() == before && a_depth < 4) {
					AddParts(a_out, Attached(*part), a_depth + 1);
				}
			}
		}

		std::vector<const Mod*> BuiltFrom(RE::TESForm& a_form)
		{
			const auto all = a_form.GetObjectTemplate();
			const auto item = all ? StandardItem(all->items) : nullptr;
			return item ? Attached(*item) : std::vector<const Mod*>{};
		}

		// The models of power armor hang on its standard parts. The first one is the plate itself. A lamp after it would
		// need a place on the helmet, so it is left out. False for the frame, which has a model like clothes do.
		bool AddPlate(Model& a_out, RE::TESObjectARMO& a_armor)
		{
			Model parts;
			AddParts(parts, BuiltFrom(a_armor));
			if (!parts.files.empty()) {
				a_out.files.push_back(parts.files.front());
				a_out.swaps.insert(a_out.swaps.end(), parts.swaps.begin(), parts.swaps.end());
			}
			return !parts.files.empty();
		}

		void AddRobot(Model& a_out, RE::TESNPC& a_robot)
		{
			const auto race = a_robot.GetFormRace();
			Model      parts;
			AddModel(parts, race ? &race->skeletonModel[0] : nullptr);
			if (!parts.files.empty()) {
				AddParts(parts, BuiltFrom(a_robot));
				a_out = std::move(parts);
				a_out.built = true;
			}
		}

		std::string ModelText(const Model& a_model)
		{
			std::string files, swaps;
			for (const auto& file : a_model.files) {
				files += (files.empty() ? "" : ",") + JsonText(file);
			}
			for (const auto swap : a_model.swaps) {
				swaps += std::format("{}{:08X}", swaps.empty() ? "" : ",", swap);
			}
			return std::format("\"models\":[{}],\"swaps\":\"{}\",\"built\":{}", files, swaps, a_model.built);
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

		// How much of the target's armor this round ignores. AmmoModifiers.esp has it.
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
				const auto             form = Find(key);
				if (const auto armor = form ? form->As<RE::TESObjectARMO>() : nullptr) {
					if (!armor->HasKeywordID(POWER_ARMOR) || !AddPlate(out, *armor)) {
						Wear(out, *armor, covered);
					}
				} else if (const auto robot = form ? form->As<RE::TESNPC>() : nullptr) {
					AddRobot(out, *robot);
				} else if (const auto race = form ? form->As<RE::TESRace>() : nullptr; race && !(covered & HEAD)) {
					AddHead(out, *race);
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
		for (const auto& [who, count] : kills) {
			a_save->WriteRecordData(who.first);
			a_save->WriteRecordData(who.second);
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
			std::uint32_t base = 0, body = 0, times = 0;
			if (!read(base) || !read(body) || !read(times)) {
				REX::ERROR("the saved codex is cut off");
				return;
			}
			const Who who{ a_save->ResolveFormID(base).value_or(0), a_save->ResolveFormID(body).value_or(0) };
			if (who != Who{}) {
				kills[who] += times;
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
		std::string killed, inBag, seen;
		const auto  add = [](std::string& a_out, const std::string& a_text) { a_out += (a_out.empty() ? "" : ",") + a_text; };
		for (const auto& [who, count] : kills) {
			add(killed, std::format("[{},{},{}]", JsonText(Key(who.first)), JsonText(Key(who.second)), count));
		}
		for (const auto& [form, count] : carried) {
			if (const auto key = Key(form); !key.empty() && count) {
				add(inBag, std::format("{}:{}", JsonText(key), count));
			}
		}
		for (const auto form : found) {
			if (const auto key = Key(form); !key.empty()) {
				add(seen, JsonText(key));
			}
		}
		return std::format("\"kills\":[{}],\"carried\":{{{}}},\"found\":[{}]", killed, inBag, seen);
	}

	std::string Facts(std::string_view a_keys)
	{
		std::string out;
		std::size_t missing = 0;
		for (const auto piece : std::views::split(a_keys, ';')) {
			const std::string_view key{ piece.begin(), piece.end() };
			const auto             form = Find(key);
			const auto             object = form ? form->As<RE::TESBoundObject>() : nullptr;
			out += std::format("{}{}:{{", out.empty() ? "" : ",", JsonText(key));
			if (!object) {
				++missing;
				out += "\"missing\":true}";
				continue;
			}
			out += Items::DescribeRecord(*object);
			if (const auto weapon = form->As<RE::TESObjectWEAP>()) {
				const auto now = Numbers(*weapon);
				const auto own = weapon->weaponData.rangedData ? weapon->weaponData.rangedData->overrideProjectile : nullptr;
				out += std::format(",\"damage\":{:.1f},\"speed\":{:.3f},\"weight\":{:.2f},\"magazine\":{},\"pellets\":{},{}",
					now.damage + Items::BlastOf(own), now.speed, now.weight, now.magazine, now.pellets, ModelText(GunModel(*weapon)));
			} else if (const auto armor = form->As<RE::TESObjectARMO>()) {
				out += std::format(",\"armor\":{},\"weight\":{:.2f}", armor->armorData.rating, armor->armorData.weight);
			} else if (const auto ammo = form->As<RE::TESAmmo>()) {
				const auto blast = Items::BlastOf(ammo->data.projectile);
				out += std::format(",\"damage\":{:.1f},\"blast\":{:.1f},\"pierce\":{:.1f},{}", ammo->data.damage + blast, blast, Pierce(*ammo), ModelText(ItemModel(*ammo)));
			}
			out += '}';
		}
		if (missing) {
			REX::INFO("codex: {} records are not in this load order", missing);
		}
		return std::format("{{{}}}", out);
	}

	std::string Look(std::string_view a_keys)
	{
		const auto model = WornModel(a_keys);
		REX::INFO("codex: {} models for {}", model.files.size(), a_keys);
		return std::format("{{\"wear\":{},{}}}", JsonText(a_keys), ModelText(model));
	}
}
