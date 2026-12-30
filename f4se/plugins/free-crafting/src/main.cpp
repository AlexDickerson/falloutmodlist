#include "Rule.h"

#include <Startup.h>

#include <RE/C/CONDITIONITEMOBJECT.h>
#include <REX/W32/KERNEL32.h>

namespace
{
	using Recipe = RE::BGSConstructibleObject;
	using Mod = RE::BGSMod::Attachment::Mod;

	bool Enabled(const Rule::Info& a_switch)
	{
		return REX::W32::GetPrivateProfileIntA("Free", a_switch.key, a_switch.on ? 1 : 0, ".\\Data\\F4SE\\Plugins\\FreeCrafting.ini") != 0;
	}

	Rule::Made Made(const RE::TESForm& a_created)
	{
		switch (a_created.GetFormType()) {
		case RE::ENUM_FORM_ID::kOMOD:
			switch (static_cast<const Mod&>(a_created).targetFormType.get()) {
			case RE::ENUM_FORM_ID::kWEAP:
				return Rule::Made::kWeaponMod;
			case RE::ENUM_FORM_ID::kARMO:
				return Rule::Made::kArmorMod;
			case RE::ENUM_FORM_ID::kNPC_:
				return Rule::Made::kRobotMod;
			default:
				return Rule::Made::kOtherMod;
			}
		case RE::ENUM_FORM_ID::kARMO:
			return Rule::Made::kArmor;
		case RE::ENUM_FORM_ID::kWEAP: {
			const auto type = static_cast<const RE::TESObjectWEAP&>(a_created).weaponData.type.get();
			return type == RE::WEAPON_TYPE::kGrenade || type == RE::WEAPON_TYPE::kMine ?
			           Rule::Made::kExplosive :
			           Rule::Made::kWeapon;
		}
		case RE::ENUM_FORM_ID::kAMMO:
			return Rule::Made::kAmmo;
		case RE::ENUM_FORM_ID::kALCH:
			return Rule::Made::kAid;
		default:
			return Rule::Made::kOther;
		}
	}

	Rule::Test Classify(const RE::TESConditionItem& a_item)
	{
		const auto& data = a_item.data;
		if (data.valueIsGlobal || data.value != 1.0F) {
			return Rule::Test::kOther;
		}

		const auto function = data.functionData.function.get();
		const bool selfEqual = data.condition == 0 && data.object.get() == RE::CONDITIONITEMOBJECT::kSelf && !data.swapsSubjectAndTarget;
		if (function == RE::SCRIPT_OUTPUT::kScript_GetGlobalValue && selfEqual) {
			return Rule::Test::kGlobalOne;
		}
		if (function == RE::SCRIPT_OUTPUT::kScript_HasPerk && (data.condition == 0 || data.condition == 3)) {  // ==, >=
			return selfEqual ? Rule::Test::kSelfPerkOne : Rule::Test::kRequiredPerk;
		}
		return Rule::Test::kOther;
	}

	// Takes the materials away. A loose part among them stays: that recipe swaps one part for another, as the suits' heavy
	// limbs do, and without the cost the part would come from nothing. Returns whether anything is still asked for.
	bool RemoveMaterials(Recipe& a_recipe, const std::unordered_set<const RE::TESForm*>& a_looseParts)
	{
		auto* items = a_recipe.requiredItems;
		if (!items) {
			return false;
		}
		// Not erase(it) in a loop: the library's BSTArray::erase returns end(), not the next element, which left every
		// material after the first in place.
		const auto kept = std::remove_if(items->begin(), items->end(), [&](const auto& a_item) { return !a_looseParts.contains(a_item.first); });
		items->erase(kept, items->end());
		if (items->empty()) {
			a_recipe.requiredItems = nullptr;  // how the game's own recipes without materials look
			return false;
		}
		return true;
	}

	void Apply()
	{
		auto* data = RE::TESDataHandler::GetSingleton();
		if (!data) {
			REX::ERROR("no data handler, so nothing was changed");
			return;
		}

		std::unordered_set<const RE::TESForm*> looseParts;
		for (auto* mod : data->GetFormArray<Mod>()) {
			if (mod) {
				if (const auto* part = mod->GetLooseMod()) {
					looseParts.insert(part);
				}
			}
		}

		std::array<bool, Rule::SWITCHES.size()> on{};
		for (std::size_t i = 0; i < on.size(); ++i) {
			on[i] = Enabled(Rule::SWITCHES[i]);
		}

		std::array<std::uint32_t, Rule::SWITCHES.size()> changed{};
		std::uint32_t                                    perks = 0, kept = 0, off = 0, never = 0;
		for (auto* recipe : data->GetFormArray<Recipe>()) {
			// Recipes our patches switched off make nothing, and fall out here or at the bench keyword.
			if (!recipe || !recipe->createdItem) {
				++never;
				continue;
			}
			const char* bench = recipe->benchKeyword ? recipe->benchKeyword->formEditorID.c_str() : "";
			const auto  sorted = Rule::Sort(Made(*recipe->createdItem), bench ? bench : "");
			if (!sorted) {
				++never;
				continue;
			}
			const auto index = static_cast<std::size_t>(*sorted);
			if (!on[index]) {
				++off;
				continue;
			}
			perks += Rule::RemovePerks(recipe->conditions.head, Classify);
			if (RemoveMaterials(*recipe, looseParts)) {
				++kept;
				REX::INFO("still costs a loose part: recipe {:08X}", recipe->GetFormID());
			}
			++changed[index];
		}

		for (std::size_t i = 0; i < on.size(); ++i) {
			REX::INFO("{} = {}: {} recipes", Rule::SWITCHES[i].key, on[i] ? 1 : 0, changed[i]);
		}
		REX::INFO("{} perk requirements removed, {} recipes keep a loose part, {} left alone by a switch, {} never touched", perks, kept, off, never);
	}

	void OnMessage(F4SE::MessagingInterface::Message* a_message)
	{
		static bool done = false;
		if (a_message->type == F4SE::MessagingInterface::kGameDataReady && a_message->data && !std::exchange(done, true)) {
			Apply();
		}
	}
}

// F4SE 0.6.23 loads a plugin only if it exports F4SEPlugin_Query as well as F4SEPlugin_Load.
F4SE_PLUGIN_QUERY(const F4SE::QueryInterface* a_f4se, F4SE::PluginInfo* a_info)
{
	a_info->infoVersion = F4SE::PluginInfo::kVersion;
	a_info->name = "FreeCrafting";
	a_info->version = 1;
	return !a_f4se->IsEditor() && a_f4se->RuntimeVersion() == F4SE::RUNTIME_1_10_163;
}

F4SE_PLUGIN_LOAD(const F4SE::LoadInterface* a_f4se)
{
	if (a_f4se->IsEditor() || a_f4se->RuntimeVersion() != F4SE::RUNTIME_1_10_163) {
		return false;
	}
	Startup::Init(a_f4se);
	F4SE::GetMessagingInterface()->RegisterListener(OnMessage);
	return true;
}
