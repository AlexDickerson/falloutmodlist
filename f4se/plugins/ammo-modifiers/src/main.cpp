#include "ArmorPierce.h"
#include <DamageThresholdAPI.h>
#include <Startup.h>

#include <cmath>
#include <cstddef>
#include <unordered_map>
#include <utility>
#include <vector>

namespace
{
	constexpr std::string_view PLUGIN_FILE{ "AmmoModifiers.esp" };
	constexpr RE::TESFormID    TIERS_ID{ 0x800 };

	// The game keeps changed globals in the save, which would hide later edits to the ESP. So the value the
	// ESP had at startup is put back when a game starts or loads.
	struct Tier
	{
		RE::TESGlobal* pierce;
		float          fromPlugin;
	};

	// Filled once, before any save loads, and only read after that. Hits arrive on several threads.
	std::vector<Tier>                                   tiers;
	std::unordered_map<const RE::TESAmmo*, std::size_t> tierByAmmo;

	void Modify(const DamageThreshold::Shot& a_shot, DamageThreshold::Modifiers& a_modifiers)
	{
		if (const auto it = tierByAmmo.find(a_shot.ammo); it != tierByAmmo.end()) {
			ArmorPierce::Apply(a_modifiers.thresholdReduction, tiers[it->second].pierce->value);
		}
	}

	void LoadTier(const RE::BGSListForm& a_list)
	{
		const auto first = !a_list.arrayOfForms.empty() ? a_list.arrayOfForms[0] : nullptr;
		const auto pierce = first ? first->As<RE::TESGlobal>() : nullptr;
		if (!pierce || !ArmorPierce::Valid(pierce->value)) {
			REX::ERROR("skipped tier {:08X}: it must start with a global that is 0 or more", a_list.GetFormID());
			return;
		}

		std::size_t added = 0;
		for (std::uint32_t i = 1; i < a_list.arrayOfForms.size(); ++i) {
			const auto form = a_list.arrayOfForms[i];
			const auto ammo = form ? form->As<RE::TESAmmo>() : nullptr;
			if (!ammo) {
				REX::WARN("entry {} of tier {:08X} is not ammo", i, a_list.GetFormID());
			} else if (!tierByAmmo.emplace(ammo, tiers.size()).second) {
				REX::WARN("ammo {:08X} is in more than one tier; the first one counts", ammo->GetFormID());
			} else {
				++added;
			}
		}
		tiers.push_back({ pierce, pierce->value });
		REX::INFO("tier {:08X}: ignores {} armor, {} ammo types", a_list.GetFormID(), pierce->value, added);
	}

	void Start()
	{
		const auto data = RE::TESDataHandler::GetSingleton();
		const auto lists = data ? data->LookupForm<RE::BGSListForm>(TIERS_ID, PLUGIN_FILE) : nullptr;
		if (!lists) {
			REX::ERROR("{} is missing, so no ammo pierces armor", PLUGIN_FILE);
			return;
		}
		for (const auto form : lists->arrayOfForms) {
			if (const auto list = form ? form->As<RE::BGSListForm>() : nullptr) {
				LoadTier(*list);
			}
		}

		// Registered last, so a hit never sees half-filled tables.
		const auto api = DamageThreshold::Request();
		if (!api || !api->AddModifier(Modify)) {
			REX::ERROR("Damage Threshold is missing, too old or not working, so no ammo pierces armor");
			return;
		}
		REX::INFO("connected to Damage Threshold");
	}

	void OnMessage(F4SE::MessagingInterface::Message* a_message)
	{
		switch (a_message->type) {
		case F4SE::MessagingInterface::kGameDataReady:
			if (static bool started = false; a_message->data && !std::exchange(started, true)) {
				Start();
			}
			break;
		case F4SE::MessagingInterface::kNewGame:
		case F4SE::MessagingInterface::kPostLoadGame:
			for (const auto& tier : tiers) {
				tier.pierce->value = tier.fromPlugin;
			}
			break;
		default:
			break;
		}
	}
}

// F4SE 0.6.23 loads a plugin only if it exports F4SEPlugin_Query as well as F4SEPlugin_Load.
F4SE_PLUGIN_QUERY(const F4SE::QueryInterface* a_f4se, F4SE::PluginInfo* a_info)
{
	a_info->infoVersion = F4SE::PluginInfo::kVersion;
	a_info->name = "AmmoModifiers";
	a_info->version = 1;
	return !a_f4se->IsEditor() && a_f4se->RuntimeVersion() == F4SE::RUNTIME_1_10_163;
}

F4SE_PLUGIN_LOAD(const F4SE::LoadInterface* a_f4se)
{
	if (a_f4se->IsEditor() || a_f4se->RuntimeVersion() != F4SE::RUNTIME_1_10_163) {
		return false;
	}
	Startup::Init(a_f4se);
	return F4SE::GetMessagingInterface()->RegisterListener(OnMessage);
}
