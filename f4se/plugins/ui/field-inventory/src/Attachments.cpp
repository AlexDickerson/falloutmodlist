#include "Attachments.h"

#include "AttachPoints.h"
#include "AttachRules.h"
#include "Items.h"
#include "Json.h"

#include <algorithm>
#include <map>

namespace Attachments
{
	namespace
	{
		using Mod = RE::BGSMod::Attachment::Mod;
		using Kind = AttachPoints::Kind;
		using Stack = RE::BGSInventoryItem::Stack;

		constexpr std::uint8_t ANY_INDEX{ 0xFF };

		struct Installed
		{
			Mod*         mod;
			std::uint8_t index;
		};

		std::vector<Installed> InstalledParts(const RE::ExtraDataList* a_extra)
		{
			std::vector<Installed> out;
			if (const auto parts = a_extra ? a_extra->GetByType<RE::BGSObjectInstanceExtra>() : nullptr) {
				for (const auto& part : parts->GetIndexData()) {
					const auto form = part.disabled ? nullptr : RE::TESForm::GetFormByID(part.objectID);
					if (form && form->Is(RE::ENUM_FORM_ID::kOMOD)) {
						out.push_back({ static_cast<Mod*>(form), part.index });
					}
				}
			}
			return out;
		}

		std::vector<std::uint16_t> Points(const RE::BGSAttachParentArray& a_array)
		{
			std::vector<std::uint16_t> out;
			for (std::uint32_t i = 0; a_array.array && i < a_array.size; ++i) {
				out.push_back(a_array.array[i].keywordIndex);
			}
			return out;
		}

		AttachRules::Part Rule(const Mod& a_mod)
		{
			return { a_mod.GetFormID(), a_mod.attachPoint.keywordIndex, Points(a_mod.attachParents) };
		}

		std::string_view PointName(std::uint16_t a_point)
		{
			const auto keyword = RE::BGSKeyword::GetTypedKeywordByIndex(RE::KeywordType::kAttachPoint, a_point);
			return keyword && keyword->formEditorID.c_str() ? std::string_view{ keyword->formEditorID.c_str() } : std::string_view{};
		}

		std::string_view Name(const Mod& a_mod)
		{
			const auto name = a_mod.GetFullName();
			return name ? name : "";
		}

		Kind KindOf(const Mod& a_mod)
		{
			return AttachPoints::Classify(PointName(a_mod.attachPoint.keywordIndex), Name(a_mod));
		}

		// The workbench's own question: right kind of item, the keywords the part asks for, and a point that takes it.
		bool GameSaysItFits(Mod& a_mod, RE::TESObjectWEAP& a_gun, RE::ExtraDataList* a_extra)
		{
			using func_t = bool (*)(Mod*, RE::TESForm*, RE::ExtraDataList*);
			static const REL::Relocation<func_t> func{ REL::ID(509890) };
			return func(&a_mod, &a_gun, a_extra);
		}

		// The parts the gun is made with, if it is built without any choice.
		template <class F>
		bool AnyStandard(const RE::TESObjectWEAP& a_gun, F a_test)
		{
			for (const auto item : a_gun.objectTemplate.items) {
				if (!item || !item->isDefault) {
					continue;
				}
				RE::BGSMod::Container::Data data{};
				item->GetData(&data);
				for (std::uint32_t i = 0; data.attachments && i < data.attachmentCount; ++i) {
					if (data.attachments[i].mod && a_test(*data.attachments[i].mod)) {
						return true;
					}
				}
			}
			return false;
		}

		bool IsStandard(const RE::TESObjectWEAP& a_gun, const Mod& a_mod)
		{
			return AnyStandard(a_gun, [&](const Mod& a_part) { return &a_part == &a_mod; });
		}

		bool HasStandard(const RE::TESObjectWEAP& a_gun, std::uint16_t a_point)
		{
			return AnyStandard(a_gun, [&](const Mod& a_part) { return a_part.attachPoint.keywordIndex == a_point; });
		}

		enum class Cost
		{
			kItem,    // has an item in the inventory while it is off the gun
			kFree,    // stands for an empty place, or comes with every gun of the kind
			kNoItem   // taking it off would lose it
		};

		Cost CostOf(const RE::TESObjectWEAP& a_gun, Mod& a_mod)
		{
			if (AttachRules::IsNothing(Name(a_mod))) {
				return Cost::kFree;
			}
			if (a_mod.GetLooseMod()) {
				return Cost::kItem;
			}
			return IsStandard(a_gun, a_mod) ? Cost::kFree : Cost::kNoItem;
		}

		struct Carried
		{
			Mod*                mod;
			RE::TESObjectMISC*  item;
			std::uint32_t       count;
		};

		std::vector<Carried> CarriedParts(RE::PlayerCharacter& a_player)
		{
			std::vector<std::pair<RE::TESObjectMISC*, std::uint32_t>> items;
			{
				const RE::BSAutoReadLock lock{ a_player.inventoryList->rwLock };
				for (const auto& entry : a_player.inventoryList->data) {
					const auto item = entry.object ? entry.object->As<RE::TESObjectMISC>() : nullptr;
					if (!item || !item->IsLooseMod()) {
						continue;
					}
					std::uint32_t count = 0;
					for (auto stack = entry.stackData.get(); stack; stack = stack->nextStack.get()) {
						count += stack->GetCount();
					}
					if (count > 0) {
						items.emplace_back(item, count);
					}
				}
			}
			std::vector<Carried> out;
			for (const auto& [item, count] : items) {
				RE::BSScrapArray<Mod*> mods;
				Mod::FindModsForLooseMod(item, mods);
				for (const auto mod : mods) {
					if (mod) {
						out.push_back({ mod, item, count });
					}
				}
			}
			return out;
		}

		// Of the muzzle parts only suppressors are changed away from a workbench (Alex, 2026-12-29).
		bool Suppressor(const Mod& a_mod)
		{
			constexpr RE::TESFormID    HAS_SILENCER{ 0x1E05D6 };  // Fallout4.esm
			RE::BGSMod::Container::Data data{};
			a_mod.Container::GetData(&data);
			const auto keyword = RE::TESForm::GetFormByID(HAS_SILENCER);
			for (std::uint32_t i = 0; data.propertyMods && i < data.propertyModCount; ++i) {
				const auto& change = data.propertyMods[i];
				// Compared and never read through: a form here may be held as its address or as its number.
				if (change.target == static_cast<std::uint32_t>(RE::BGSMod::Property::WEAPON::kKeywords) && change.type == RE::BGSMod::Property::TYPE::kForm &&
					(change.data.fv.formID == HAS_SILENCER || change.data.form == keyword)) {
					return true;
				}
			}
			std::string name{ Name(a_mod) };
			std::ranges::transform(name, name.begin(), [](unsigned char a_char) { return static_cast<char>(std::tolower(a_char)); });
			return name.contains("suppressor") || name.contains("silencer");
		}

		bool FieldPart(const Mod& a_mod)
		{
			const auto kind = KindOf(a_mod);
			return kind != Kind::kBench && (kind != Kind::kMuzzle || Suppressor(a_mod));
		}

		// The part for an empty place that this gun knows, such as "[Muzzle] None".
		// Failing that, the part the gun is made with. A muzzle device that is an item has to be in the bag for this: it went
		// there when the suppressor went on, and it can't be fitted any other way in the field.
		Mod* EmptyPart(RE::TESObjectWEAP& a_gun, RE::ExtraDataList* a_extra, std::uint16_t a_point, const Mod* a_now, const std::vector<Carried>& a_carried)
		{
			Mod* standard = nullptr;
			for (const auto mod : RE::TESDataHandler::GetSingleton()->GetFormArray<Mod>()) {
				if (!mod || mod == a_now || mod->attachPoint.keywordIndex != a_point) {
					continue;
				}
				const bool nothing = AttachRules::IsNothing(Name(*mod));
				const bool payable = !mod->GetLooseMod() || (KindOf(*mod) == Kind::kMuzzle && std::ranges::any_of(a_carried, [&](const Carried& a_part) { return a_part.mod == mod; }));
				if ((!nothing && (standard || !payable || !IsStandard(a_gun, *mod))) || !GameSaysItFits(*mod, a_gun, a_extra)) {
					continue;
				}
				if (nothing) {
					return mod;
				}
				standard = mod;
			}
			return standard;
		}

		// How the part on a point can come off.
		struct Off
		{
			bool possible{ false };
			Mod* instead{ nullptr };  // what goes on in its place
		};

		Off WaysOff(RE::TESObjectWEAP& a_gun, RE::ExtraDataList* a_extra, Mod& a_now, const std::vector<Carried>& a_carried)
		{
			if (!FieldPart(a_now) || AttachRules::IsNothing(Name(a_now)) || CostOf(a_gun, a_now) != Cost::kItem) {
				return {};
			}
			const auto instead = EmptyPart(a_gun, a_extra, a_now.attachPoint.keywordIndex, &a_now, a_carried);
			// Without a sight a gun can't be aimed, and without a magazine it holds nothing. A gun that is made with a part
			// there would have a gap, so its part has to go back on instead.
			const auto kind = KindOf(a_now);
			const bool gap = (kind != Kind::kMuzzle && kind != Kind::kRail) || HasStandard(a_gun, a_now.attachPoint.keywordIndex);
			return { instead || !gap, instead };
		}

		// Parts that would go with the old one and can't be given back.
		Mod* Lost(const RE::TESObjectWEAP& a_gun, const std::vector<Installed>& a_parts, const Mod* a_old, const Mod* a_new)
		{
			std::vector<AttachRules::Part> rules;
			for (const auto& part : a_parts) {
				rules.push_back(Rule(*part.mod));
			}
			const auto added = a_new ? std::optional{ Rule(*a_new) } : std::nullopt;
			auto       gone = AttachRules::Orphans(Points(a_gun.attachParents), std::move(rules), a_old ? a_old->GetFormID() : 0, added ? &*added : nullptr);
			if (a_old) {
				gone.push_back(a_old->GetFormID());
			}
			for (const auto id : gone) {
				const auto mod = static_cast<Mod*>(RE::TESForm::GetFormByID(id));
				if (mod && CostOf(a_gun, *mod) == Cost::kNoItem) {
					return mod;
				}
			}
			return nullptr;
		}

		// ---- the numbers a part changes
		struct Number
		{
			const char*                    label;
			RE::BGSMod::Property::WEAPON   property;
			bool                           whole;
			double                         scale;
			const char*                    unit;
			double (*read)(const RE::TESObjectWEAP::InstanceData&);
		};

		using Property = RE::BGSMod::Property::WEAPON;
		constexpr std::array NUMBERS{
			Number{ "Magazine", Property::kAmmoCapacity, true, 1.0, "", [](const RE::TESObjectWEAP::InstanceData& a_data) { return static_cast<double>(a_data.ammoCapacity); } },
			Number{ "Base damage", Property::kAttackDamage, true, 1.0, "", [](const RE::TESObjectWEAP::InstanceData& a_data) { return static_cast<double>(a_data.attackDamage); } },
			Number{ "Range", Property::kMaxRange, false, 1.0 / 70.0, " m", [](const RE::TESObjectWEAP::InstanceData& a_data) { return static_cast<double>(a_data.maxRange); } },
			Number{ "Weight", Property::kWeight, false, 1.0, "", [](const RE::TESObjectWEAP::InstanceData& a_data) { return static_cast<double>(a_data.weight); } },
		};

		// What the parts make of a number the item starts with. Numbers for one kind of damage name that kind in a_form.
		double Apply(double a_base, std::uint32_t a_property, bool a_whole, const std::vector<const Mod*>& a_parts, const RE::TESForm* a_form = nullptr)
		{
			using Change = AttachRules::Change;
			std::vector<Change> changes;
			for (const auto mod : a_parts) {
				RE::BGSMod::Container::Data data{};
				mod->Container::GetData(&data);
				for (std::uint32_t i = 0; data.propertyMods && i < data.propertyModCount; ++i) {
					const auto& change = data.propertyMods[i];
					if (change.target != a_property || (a_form && change.data.fv.formID != a_form->GetFormID())) {
						continue;
					}
					const bool isFloat = change.type == RE::BGSMod::Property::TYPE::kFloat;
					const auto op = change.op == RE::BGSMod::Property::OP::kSet ? Change::Op::kSet :
					                change.op == RE::BGSMod::Property::OP::kMul ? Change::Op::kMultiply :
					                                                              Change::Op::kAdd;
					const auto value = a_form ? static_cast<double>(change.data.fv.value) : isFloat ? static_cast<double>(change.data.mm.min.f) : static_cast<double>(change.data.mm.min.i);
					changes.push_back({ op, value, mod->priority });
				}
			}
			return AttachRules::Apply(a_base, std::move(changes), a_whole);
		}

		double Compute(const RE::TESObjectWEAP& a_gun, const Number& a_number, const std::vector<const Mod*>& a_parts)
		{
			return Apply(a_number.read(a_gun.weaponData), static_cast<std::uint32_t>(a_number.property), a_number.whole, a_parts);
		}

		// The parts before and after a_new has taken the place of a_old.
		std::pair<std::vector<const Mod*>, std::vector<const Mod*>> Swap(const std::vector<Installed>& a_parts, const Mod* a_old, const Mod& a_new)
		{
			std::vector<const Mod*> before, after{ &a_new };
			for (const auto& part : a_parts) {
				before.push_back(part.mod);
				if (part.mod != a_old) {
					after.push_back(part.mod);
				}
			}
			return { before, after };
		}

		void AppendChange(std::string& a_out, const char* a_label, double a_change, const char* a_unit)
		{
			const double change = std::round(a_change * 10.0) / 10.0;
			if (change != 0.0) {
				a_out += std::format("{}[{},\"{}{:g}{}\"]", a_out.empty() ? "" : ",", JsonText(a_label), change > 0 ? "+" : "", change, a_unit);
			}
		}

		// Another plugin or the item's own template may change a number as well. Then say nothing rather than something wrong.
		bool Explains(double a_computed, double a_real) { return std::abs(a_computed - a_real) <= std::max(0.6, std::abs(a_computed) * 0.01); }

		const RE::TESForm* EnergyDamage()
		{
			static const RE::TESForm* found = [] {
				const RE::TESForm* out = nullptr;
				const auto         stats = RE::ActorValue::GetSingleton();
				const auto         data = RE::TESDataHandler::GetSingleton();
				if (stats && data) {
					for (const auto type : data->GetFormArray<RE::BGSDamageType>()) {
						if (type && type->data.resistance == stats->energyResistance) {
							out = type;
							break;
						}
					}
				}
				return out;
			}();
			return found;
		}

		double Against(const RE::TESObjectARMO::InstanceData& a_data, const RE::TESForm* a_type)
		{
			if (a_data.damageTypes) {
				for (const auto& entry : *a_data.damageTypes) {
					if (entry.first == a_type) {
						return entry.second.i;
					}
				}
			}
			return 0.0;
		}

		std::string Changes(const RE::TESObjectARMO& a_armor, const RE::TESObjectARMO::InstanceData* a_instance, const std::vector<Installed>& a_parts, const Mod* a_old, const Mod& a_new)
		{
			using Target = RE::BGSMod::Property::ARMOR;
			std::string out;
			if (!a_instance) {
				return out;
			}
			const auto [before, after] = Swap(a_parts, a_old, a_new);
			const auto add = [&](const char* a_label, Target a_target, bool a_whole, double a_base, double a_real, const RE::TESForm* a_form = nullptr) {
				const auto   target = static_cast<std::uint32_t>(a_target);
				const double now = Apply(a_base, target, a_whole, before, a_form);
				if (Explains(now, a_real)) {
					AppendChange(out, a_label, Apply(a_base, target, a_whole, after, a_form) - now, "");
				}
			};
			const auto& base = a_armor.armorData;
			add("Damage Threshold", Target::kRating, true, base.rating, a_instance->rating);
			if (const auto energy = EnergyDamage()) {
				add("Energy Threshold", Target::kDamageTypes, true, Against(base, energy), Against(*a_instance, energy), energy);
			}
			add("Weight", Target::kWeight, false, base.weight, a_instance->weight);
			return out;
		}

		// The projectile the parts give the gun in place of its own or its round's, if any does.
		const RE::BGSProjectile* PartProjectile(const std::vector<const Mod*>& a_parts)
		{
			const RE::BGSProjectile* out = nullptr;
			int                      priority = -1;
			for (const auto mod : a_parts) {
				RE::BGSMod::Container::Data data{};
				mod->Container::GetData(&data);
				for (std::uint32_t i = 0; data.propertyMods && i < data.propertyModCount; ++i) {
					const auto& change = data.propertyMods[i];
					if (change.target == static_cast<std::uint32_t>(Property::kRangedOverrideProjectile) && change.type == RE::BGSMod::Property::TYPE::kForm &&
						change.data.form && mod->priority >= priority) {
						out = change.data.form->As<RE::BGSProjectile>();
						priority = mod->priority;
					}
				}
			}
			return out;
		}

		std::string Changes(const RE::TESObjectWEAP& a_gun, const RE::TESObjectWEAP::InstanceData* a_instance, const std::vector<Installed>& a_parts, const Mod* a_old, const Mod& a_new)
		{
			auto [before, after] = Swap(a_parts, a_old, a_new);
			// What hangs on the old part and finds no place on the new one comes off with it.
			std::vector<AttachRules::Part> rules;
			for (const auto& part : a_parts) {
				rules.push_back(Rule(*part.mod));
			}
			const auto added = Rule(a_new);
			const auto gone = AttachRules::Orphans(Points(a_gun.attachParents), std::move(rules), a_old ? a_old->GetFormID() : 0, &added);
			std::erase_if(after, [&](const Mod* a_part) { return a_part != &a_new && std::ranges::find(gone, a_part->GetFormID()) != gone.end(); });
			std::string out;
			for (const auto& number : NUMBERS) {
				const double now = Compute(a_gun, number, before);
				if (a_instance && Explains(now, number.read(*a_instance))) {
					AppendChange(out, number.label, (Compute(a_gun, number, after) - now) * number.scale, number.unit);
				}
			}
			// A part with a projectile of its own changes the explosion, such as a launcher that fires several.
			const auto from = PartProjectile(before);
			const auto to = PartProjectile(after);
			if (a_instance && from != to) {
				const auto base = a_gun.weaponData.rangedData ? a_gun.weaponData.rangedData->overrideProjectile : nullptr;
				const auto otherwise = base ? base : a_instance->ammo ? a_instance->ammo->data.projectile : nullptr;
				AppendChange(out, "Blast", Items::BlastOf(to ? to : otherwise) - Items::Blast(*a_instance), "");
			}
			return out;
		}

		// ---- the inventory
		struct Found
		{
			std::uint32_t stackID;
			bool          equipped;
		};

		using Counts = std::map<std::vector<std::uint32_t>, std::uint32_t>;

		// How many copies of the gun there are of each build. A stack has no lasting ID, and the game merges equal ones.
		Counts CountBuilds(RE::BGSInventoryList& a_inventory, const RE::TESBoundObject& a_gun)
		{
			Counts                   out;
			const RE::BSAutoReadLock lock{ a_inventory.rwLock };
			for (const auto& item : a_inventory.data) {
				if (item.object == &a_gun) {
					for (auto stack = item.stackData.get(); stack; stack = stack->nextStack.get()) {
						out[SortedParts(stack->extra.get())] += stack->GetCount();
					}
				}
			}
			return out;
		}

		template <class F>
		std::optional<Found> FindStack(RE::BGSInventoryList& a_inventory, const RE::TESBoundObject& a_gun, F a_test)
		{
			const RE::BSAutoReadLock lock{ a_inventory.rwLock };
			for (const auto& item : a_inventory.data) {
				if (item.object != &a_gun) {
					continue;
				}
				std::uint32_t id = 0;
				for (auto stack = item.stackData.get(); stack; stack = stack->nextStack.get(), ++id) {
					if (a_test(*stack)) {
						return Found{ id, stack->IsEquipped() };
					}
				}
			}
			return std::nullopt;
		}

		std::uint16_t Capacity(RE::BGSInventoryList& a_inventory, const RE::TESObjectWEAP& a_gun, std::uint32_t a_stackID)
		{
			const RE::BSAutoReadLock lock{ a_inventory.rwLock };
			for (const auto& item : a_inventory.data) {
				if (item.object == &a_gun) {
					const auto instance = static_cast<const RE::TESObjectWEAP::InstanceData*>(item.GetInstanceData(a_stackID));
					return (instance ? *instance : a_gun.weaponData).ammoCapacity;
				}
			}
			return 0;
		}

		// Thrown weapons sit in another equip index.
		const RE::BGSEquipIndex& GunIndex()
		{
			static const REL::Relocation<const RE::BGSEquipIndex*> index{ REL::ID(1148511) };
			return *index;
		}

		void Give(RE::PlayerCharacter& a_player, const RE::TESObjectWEAP& a_gun, std::uint32_t a_id)
		{
			const auto form = RE::TESForm::GetFormByID(a_id);
			if (!form || !form->Is(RE::ENUM_FORM_ID::kOMOD)) {
				return;
			}
			const auto mod = static_cast<Mod*>(form);
			if (CostOf(a_gun, *mod) == Cost::kItem) {
				a_player.AddObjectToContainer(mod->GetLooseMod(), nullptr, 1, nullptr, RE::ITEM_REMOVE_REASON::kNone);
				REX::INFO("  back in the bag: {:08X} {}", a_id, Name(*mod));
			} else {
				REX::INFO("  off the gun, without an item: {:08X} {}", a_id, Name(*mod));
			}
		}
	}

	std::vector<std::uint32_t> SortedParts(const RE::ExtraDataList* a_extra)
	{
		std::vector<std::uint32_t> out;
		if (const auto parts = a_extra ? a_extra->GetByType<RE::BGSObjectInstanceExtra>() : nullptr) {
			for (const auto& part : parts->GetIndexData()) {
				if (!part.disabled) {
					out.push_back(part.objectID);
				}
			}
		}
		std::ranges::sort(out);
		return out;
	}

	std::string Describe(RE::PlayerCharacter& a_player, RE::TESObjectWEAP& a_gun, const Stack& a_stack)
	{
		const auto extra = a_stack.extra.get();
		const auto parts = InstalledParts(extra);
		const auto carried = CarriedParts(a_player);

		const RE::TESObjectWEAP::InstanceData* instance = nullptr;
		{
			const RE::BSAutoReadLock lock{ a_player.inventoryList->rwLock };
			for (const auto& item : a_player.inventoryList->data) {
				std::uint32_t id = 0;
				for (auto stack = item.object == &a_gun ? item.stackData.get() : nullptr; stack; stack = stack->nextStack.get(), ++id) {
					if (stack == &a_stack) {
						instance = static_cast<const RE::TESObjectWEAP::InstanceData*>(item.GetInstanceData(id));
					}
				}
			}
		}

		struct Row
		{
			Kind                 kind;
			std::uint16_t        point;
			Mod*                 now;
			std::vector<Carried> options;
		};
		std::vector<Row> rows;
		for (const auto& part : parts) {
			if (const auto kind = KindOf(*part.mod); kind != Kind::kBench) {
				rows.push_back({ kind, part.mod->attachPoint.keywordIndex, part.mod, {} });
			}
		}
		for (const auto& item : carried) {
			const auto kind = KindOf(*item.mod);
			const auto point = item.mod->attachPoint.keywordIndex;
			if (!FieldPart(*item.mod) || std::ranges::any_of(parts, [&](const Installed& a_part) { return a_part.mod == item.mod; }) || !GameSaysItFits(*item.mod, a_gun, extra)) {
				continue;
			}
			auto row = std::ranges::find(rows, point, &Row::point);
			if (row == rows.end()) {
				if (std::ranges::any_of(parts, [&](const Installed& a_part) { return a_part.mod->attachPoint.keywordIndex == point; })) {
					continue;  // what is there now belongs to the workbench, a barrel for example
				}
				row = rows.insert(rows.end(), { kind, point, nullptr, {} });
			}
			row->options.push_back(item);
		}
		std::ranges::stable_sort(rows, {}, &Row::kind);

		std::string points;
		for (const auto& row : rows) {
			const auto  stuck = row.now && CostOf(a_gun, *row.now) == Cost::kNoItem;
			std::string options;
			for (const auto& option : row.options) {
				if (stuck) {
					break;
				}
				options += std::format("{}{{\"id\":{},\"name\":{},\"count\":{},\"changes\":[{}]}}", options.empty() ? "" : ",", option.mod->GetFormID(), JsonText(Name(*option.mod)), option.count,
					Changes(a_gun, instance, parts, row.now, *option.mod));
			}
			const auto off = row.now && !stuck && WaysOff(a_gun, extra, *row.now, carried).possible;
			points += std::format("{}{{\"point\":{},\"label\":{},\"now\":{},\"off\":{},\"stuck\":{},\"parts\":[{}]}}", points.empty() ? "" : ",", row.point,
				JsonText(AttachPoints::Label(row.kind, PointName(row.point))), JsonText(row.now ? Name(*row.now) : ""), off, stuck, options);
		}
		return points;
	}

	std::string Changes(const RE::BGSInventoryItem& a_item, std::uint32_t a_stackID, const Mod& a_new)
	{
		auto stack = a_item.stackData.get();
		for (std::uint32_t i = 0; stack && i < a_stackID; ++i) {
			stack = stack->nextStack.get();
		}
		if (!stack) {
			return {};
		}
		const auto parts = InstalledParts(stack->extra.get());
		const auto old = std::ranges::find_if(parts, [&](const Installed& a_part) { return a_part.mod->attachPoint.keywordIndex == a_new.attachPoint.keywordIndex; });
		const auto oldMod = old != parts.end() ? old->mod : nullptr;
		const auto instance = a_item.GetInstanceData(a_stackID);
		if (const auto gun = a_item.object ? a_item.object->As<RE::TESObjectWEAP>() : nullptr) {
			return Changes(*gun, static_cast<const RE::TESObjectWEAP::InstanceData*>(instance), parts, oldMod, a_new);
		}
		if (const auto armor = a_item.object ? a_item.object->As<RE::TESObjectARMO>() : nullptr) {
			return Changes(*armor, static_cast<const RE::TESObjectARMO::InstanceData*>(instance), parts, oldMod, a_new);
		}
		return {};
	}

	Result Fit(RE::PlayerCharacter& a_player, RE::TESObjectWEAP& a_gun, const Stack& a_stack, std::uint32_t a_point, std::uint32_t a_part)
	{
		auto&      inventory = *a_player.inventoryList;
		const auto manager = RE::ActorEquipManager::GetSingleton();
		// Kept alive, so that nothing new can turn up at its address while the gun is looked for.
		const auto kept = a_stack.extra;
		const auto extra = kept.get();
		const auto parts = InstalledParts(extra);
		if (!manager) {
			return { "The game isn't ready", {} };
		}
		if (a_player.IsInCombat()) {
			return { "Attachments are locked in combat", {} };
		}
		if (a_player.gunState == RE::GUN_STATE::kReloading) {
			return { "Finish reloading first", {} };
		}

		const auto old = std::ranges::find_if(parts, [&](const Installed& a_installed) { return a_installed.mod->attachPoint.keywordIndex == a_point; });
		const auto oldMod = old != parts.end() ? old->mod : nullptr;
		if (oldMod && KindOf(*oldMod) == Kind::kBench) {
			return { "That needs a workbench", {} };
		}

		// The page only names what it was sent, but the bag may have changed since.
		Mod*               newMod = nullptr;
		RE::TESObjectMISC* item = nullptr;
		if (a_part != 0) {
			for (const auto& carried : CarriedParts(a_player)) {
				if (carried.mod->GetFormID() == a_part && carried.mod->attachPoint.keywordIndex == a_point && FieldPart(*carried.mod)) {
					newMod = carried.mod;
					item = carried.item;
				}
			}
			if (!newMod || newMod == oldMod || !GameSaysItFits(*newMod, a_gun, extra)) {
				return { "That part doesn't fit any more", {} };
			}
		} else {
			const auto carried = CarriedParts(a_player);
			const auto off = oldMod ? WaysOff(a_gun, extra, *oldMod, carried) : Off{};
			if (!off.possible) {
				return { "That part can't come off without another in its place", {} };
			}
			newMod = off.instead;
			for (const auto& part : carried) {
				if (part.mod == newMod) {
					item = part.item;  // taken out of the bag like any part that goes on
				}
			}
		}
		if (const auto lost = Lost(a_gun, parts, oldMod, newMod)) {
			return { std::format("{} can only come off at a workbench", Name(*lost)), {} };
		}

		const auto before = SortedParts(extra);
		const bool equipped = a_stack.IsEquipped();
		const auto loaded = equipped ? a_player.GetCurrentAmmoCount(GunIndex()) : 0;
		const auto ammo = equipped ? a_player.GetCurrentAmmo(GunIndex()) : nullptr;
		const auto newID = newMod ? newMod->GetFormID() : 0;
		REX::INFO("fit {:08X} on {:08X}, point {} {}, instead of {:08X}, {}, {} loaded", newID, a_gun.GetFormID(), a_point, PointName(static_cast<std::uint16_t>(a_point)),
			oldMod ? oldMod->GetFormID() : 0, equipped ? "in hand" : "in the bag", loaded);

		// From here on as the workbench does it: put the gun away, change it, take it in hand again.
		const RE::BGSObjectInstance gun{ &a_gun, nullptr };
		if (equipped) {
			manager->UnequipObject(&a_player, &gun, 1, nullptr, 0xFFFFFFFF, false, false, true, false, nullptr);
		}
		auto found = FindStack(inventory, a_gun, [&](const Stack& a_other) { return a_other.extra.get() == extra; });
		if (!found) {  // merged with an equal one
			found = FindStack(inventory, a_gun, [&](const Stack& a_other) { return SortedParts(a_other.extra.get()) == before; });
		}
		const auto counts = CountBuilds(inventory, a_gun);
		bool       written = false;
		if (found) {
			RE::BGSInventoryItem::CheckStackIDFunctor compare{ found->stackID };
			// The game replaces only a part with the same index, and tidies up only if it is asked for the outcome.
			RE::BGSInventoryItem::ModifyModDataFunctor write{ newMod ? newMod : oldMod, static_cast<std::int8_t>(newMod ? (oldMod ? old->index : 0) : ANY_INDEX), newMod != nullptr, &written };
			inventory.FindAndWriteStackDataForItem(&a_gun, compare, write);
		}

		// The build there is one more of than before is the changed gun.
		Result result;
		for (const auto& [build, count] : CountBuilds(inventory, a_gun)) {
			const auto was = counts.find(build);
			if (count > (was != counts.end() ? was->second : 0)) {
				result.parts = build;
			}
		}
		if (!result.parts || (newMod && std::ranges::find(*result.parts, newID) == result.parts->end())) {
			REX::ERROR("the game didn't change the gun, it answered {}", written);
			result.refusal = "The game refused that part";
		}
		if (result.parts) {
			// What is gone goes back into the bag, whatever it was. What is new comes out of it.
			std::vector<std::uint32_t> gone;
			std::ranges::set_difference(before, *result.parts, std::back_inserter(gone));
			for (const auto id : gone) {
				Give(a_player, a_gun, id);
			}
			if (item && std::ranges::find(*result.parts, newID) != result.parts->end()) {
				RE::TESObjectREFR::RemoveItemData remove{ static_cast<RE::TESBoundObject*>(item), 1 };
				a_player.RemoveItem(remove);
			}
		}

		if (equipped) {
			const auto& build = result.parts ? *result.parts : before;
			const auto  now = FindStack(inventory, a_gun, [&](const Stack& a_other) { return SortedParts(a_other.extra.get()) == build; });
			if (now) {
				// Taking a gun in hand fills it, which would make every swap an instant reload. So it keeps its rounds, and what
				// a smaller magazine can't hold is loose again: the carried count includes the loaded rounds. Loading 0 rounds
				// would take the ammo off, so an empty gun gets one.
				const auto capacity = Capacity(inventory, a_gun, now->stackID);
				if (ammo && ammo->data.health == 0) {
					a_player.equippingAmmoCount = static_cast<std::int32_t>(std::clamp<std::uint32_t>(loaded, 1, std::max<std::uint32_t>(capacity, 1)));
				}
				const bool done = manager->EquipObject(&a_player, gun, now->stackID, 1, nullptr, false, false, true, false, false);
				if (!done) {
					a_player.equippingAmmoCount = -1;  // the game does this once it has used it
				}
				REX::INFO("  in hand again: {}, {} of {} loaded", done, a_player.GetCurrentAmmoCount(GunIndex()), capacity);
			} else {
				REX::ERROR("the gun is no longer in the inventory");
			}
		}
		return result;
	}
}
