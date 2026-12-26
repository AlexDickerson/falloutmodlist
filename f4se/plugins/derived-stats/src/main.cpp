#include "Rules.h"

#include <DerivedStatsAPI.h>
#include <GameThread.h>
#include <Startup.h>

// How 1.10.163 works out these stats, read from a disassembly of Fallout4.exe:
//   0x65DA30 gives an actor's maximum action points, 60 + 10 x Agility.
//   0x65DA90 gives an actor's carry weight, 200 + 10 x Strength.
//   0xDF66C0 gives how much of a value comes back each second. For action points that is a share of the maximum (6% for
//            humans), times 0.75 in combat, so a bigger maximum would also refill faster.
//   Results are kept until a value they depend on changes. Every value has a list of those that depend on it, and
//   Endurance's list has only health on it.
//   0xDBEA80 takes a weapon in hand and gives the animations ReloadSpeedMult: the weapon's own reload speed times 1 + the
//            value WeapReloadSpeedMult. 0xDF79C0 does the same when that value changes. Nothing else writes it.
//   The cost of sprinting, the range of enemies on the compass and the points of a new character come from game settings.
//   0xBB8E90, the menu that spends those points, reads their number each time it asks.
namespace
{
	// MCM's own layout: shipped defaults, then what the player changed. Works without MCM.
	constexpr const char* DEFAULTS_FILE{ ".\\Data\\MCM\\Config\\DerivedStats\\settings.ini" };
	constexpr const char* SETTINGS_FILE{ ".\\Data\\MCM\\Settings\\DerivedStats.ini" };

	constexpr float UNITS_PER_METER{ 70.0f };

	// The game can ask for a stat on any thread, so changed settings replace the whole set at once.
	std::atomic<std::shared_ptr<const Rules>> rules;  // null until the plugin is ready

	std::atomic<float> tooHeavy{ 0.0f };  // points per second that the armor takes off the refill

	float Read(const char* a_section, const char* a_name, float a_default, float a_max)
	{
		float value = a_default;
		for (const auto file : { DEFAULTS_FILE, SETTINGS_FILE }) {
			std::array<char, 32> text{};
			REX::W32::GetPrivateProfileStringA(a_section, a_name, "", text.data(), static_cast<std::uint32_t>(text.size()), file);
			const auto end = text.data() + std::strlen(text.data());
			if (end == text.data()) {
				continue;
			}
			float      number = 0.0f;
			const auto result = std::from_chars(text.data(), end, number);
			if (result.ec == std::errc{} && result.ptr == end && number >= 0.0f && number <= a_max) {
				value = number;
			} else {
				REX::WARN("[{}] {} must be a number from 0 to {}, so {} is used", a_section, a_name, a_max, value);
			}
		}
		return value;
	}

	Rules ReadRules()
	{
		Rules result;
		result.startingPoints = Read("SPECIAL", "fStartingPoints", result.startingPoints, 70.0f);
		result.poolBase = Read("ActionPoints", "fPoolBase", result.poolBase, 1000.0f);
		result.poolPerEndurance = Read("ActionPoints", "fPoolPerEndurance", result.poolPerEndurance, 100.0f);
		result.refillBase = Read("ActionPoints", "fRefillBase", result.refillBase, 100.0f);
		result.refillPerAgility = Read("ActionPoints", "fRefillPerAgility", result.refillPerAgility, 100.0f);
		result.sprintCost = Read("ActionPoints", "fSprintCost", result.sprintCost, 100.0f);
		result.carryBase = Read("CarryWeight", "fBase", result.carryBase, 10000.0f);
		result.carryPerStrength = Read("CarryWeight", "fPerStrength", result.carryPerStrength, 1000.0f);
		result.compassPerPerception = Read("Compass", "fPerPerception", result.compassPerPerception, 100.0f);
		result.reloadPerAgility = Read("Reload", "fPerAgility", result.reloadPerAgility, 20.0f);
		result.reloadPerIntelligence = Read("Reload", "fPerIntelligence", result.reloadPerIntelligence, 20.0f);
		result.needLight = Read("Armor", "fLight", result.needLight, 20.0f);
		result.needMedium = Read("Armor", "fMedium", result.needMedium, 20.0f);
		result.needHeavy = Read("Armor", "fHeavy", result.needHeavy, 20.0f);
		result.refillPerMissing = Read("Armor", "fRefillPerMissing", result.refillPerMissing, 100.0f);
		return result;
	}

	bool IsPlayer(const RE::ActorValueOwner* a_owner)
	{
		const RE::ActorValueOwner* player = RE::PlayerCharacter::GetSingleton();
		return player && a_owner == player;
	}

	struct MaxActionPoints
	{
		static constexpr std::uint64_t                ID{ 1272063 };
		static constexpr std::array<std::uint8_t, 6> START{ 0x40, 0x53, 0x48, 0x83, 0xEC, 0x40 };

		static float Hook(const RE::ActorValueOwner* a_owner, const RE::ActorValueInfo& a_info)
		{
			const auto current = IsPlayer(a_owner) ? rules.load() : nullptr;
			return current ? current->Pool(a_owner->GetActorValue(*RE::ActorValue::GetSingleton()->endurance)) : original(a_owner, a_info);
		}

		static inline decltype(&Hook) original{ nullptr };
	};

	struct CarryWeight
	{
		static constexpr std::uint64_t                ID{ 740319 };
		static constexpr std::array<std::uint8_t, 6> START{ 0x40, 0x53, 0x48, 0x83, 0xEC, 0x40 };

		static float Hook(const RE::ActorValueOwner* a_owner, const RE::ActorValueInfo& a_info)
		{
			const auto current = IsPlayer(a_owner) ? rules.load() : nullptr;
			return current ? current->Carry(a_owner->GetActorValue(*RE::ActorValue::GetSingleton()->strength)) : original(a_owner, a_info);
		}

		static inline decltype(&Hook) original{ nullptr };
	};

	struct Regeneration
	{
		static constexpr std::uint64_t                ID{ 301180 };
		static constexpr std::array<std::uint8_t, 6> START{ 0x48, 0x8B, 0xC4, 0x53, 0x55, 0x57 };

		// Points per second before the weight of armor. The game's own number for anyone but the player.
		static float WithoutArmor(RE::Actor* a_actor, const RE::ActorValueInfo* a_info, const Rules* a_rules)
		{
			const auto perSecond = original(a_actor, a_info);
			if (perSecond <= 0.0f || !a_rules) {
				return perSecond;
			}
			const auto                  values = RE::ActorValue::GetSingleton();
			const RE::ActorValueOwner& owner = *a_actor;
			// The same two values the game multiplies. The base rate leaves out chems and perks, so those still count.
			return perSecond * a_rules->RefillFactor(
								   owner.GetActorValue(*values->agility),
								   owner.GetPermanentActorValue(*values->actionPoints),
								   owner.GetBaseActorValue(*values->restoreAPRate));
		}

		static float Hook(RE::Actor* a_actor, const RE::ActorValueInfo* a_info)
		{
			const auto values = RE::ActorValue::GetSingleton();
			const bool mine = values && a_info == values->actionPoints && a_actor && a_actor == RE::PlayerCharacter::GetSingleton();
			const auto current = mine ? rules.load() : nullptr;
			return Rules::Under(WithoutArmor(a_actor, a_info, current.get()), current ? tooHeavy.load() : 0.0f).refill;
		}

		static inline decltype(&Hook) original{ nullptr };
	};

	template <class H>
	bool AsExpected()
	{
		const auto address = REL::ID(H::ID).address();
		if (std::memcmp(reinterpret_cast<const void*>(address), H::START.data(), H::START.size()) == 0) {
			return true;
		}
		REX::ERROR("the function at {:X} is not as expected; another plugin may have changed it", address);
		return false;
	}

	// These functions are called through pointers, so the hook sits at their start. The instructions it covers don't
	// depend on where they are, and move to a stub that jumps back behind them.
	template <class H>
	void Install()
	{
		const auto                   address = REL::ID(H::ID).address();
		std::array<std::uint8_t, 20> code{ 0, 0, 0, 0, 0, 0, 0xFF, 0x25, 0, 0, 0, 0 };  // jmp [rip+0], then the address
		const auto                   rest = address + H::START.size();
		std::memcpy(code.data(), H::START.data(), H::START.size());
		std::memcpy(code.data() + 12, &rest, sizeof(rest));

		auto&      trampoline = REL::GetTrampoline();
		const auto stub = trampoline.allocate(code.size());
		std::memcpy(stub, code.data(), code.size());
		H::original = reinterpret_cast<decltype(H::original)>(stub);
		trampoline.write_jmp<5>(address, H::Hook);
	}

	// CommonLibF4's ActorValueInfo is wrong here, because its std::function is bigger than the game's.
	struct Dependents
	{
		static constexpr std::uint32_t MAX{ 15 };

		std::span<RE::ActorValueInfo*, MAX> list;
		std::uint32_t&                      count;

		explicit Dependents(RE::ActorValueInfo& a_info) :
			list(reinterpret_cast<RE::ActorValueInfo**>(reinterpret_cast<std::uintptr_t>(&a_info) + 0x78), MAX),
			count(*reinterpret_cast<std::uint32_t*>(reinterpret_cast<std::uintptr_t>(&a_info) + 0x174))
		{}

		bool Has(const RE::ActorValueInfo* a_value) const
		{
			return count <= MAX && std::ranges::contains(list.first(count), a_value);
		}

		void Add(RE::ActorValueInfo* a_value)
		{
			if (!Has(a_value)) {
				list[count] = a_value;
				++count;
			}
		}
	};

	bool LinkEndurance(const RE::ActorValue& a_values)
	{
		Dependents endurance{ *a_values.endurance };
		// What the game itself put there shows that the lists are where we think they are.
		if (!endurance.Has(a_values.health) || !Dependents{ *a_values.agility }.Has(a_values.actionPoints) ||
			endurance.count + 2 > Dependents::MAX) {
			REX::ERROR("the list of stats that depend on Endurance is not as expected, so nothing was changed");
			return false;
		}
		endurance.Add(a_values.actionPoints);
		endurance.Add(a_values.fatigueAPMax);
		return true;
	}

	template <class T>
	void SetGameSetting(std::string_view a_name, T a_value)
	{
		const auto settings = RE::GameSettingCollection::GetSingleton();
		if (const auto setting = settings ? settings->GetSetting(a_name) : nullptr) {
			if constexpr (std::is_same_v<T, float>) {
				setting->SetFloat(a_value);
			} else {
				setting->SetUInt(a_value);
			}
		} else {
			REX::ERROR("the game setting {} is missing", a_name);
		}
	}

	void LoadSettings()
	{
		const auto current = std::make_shared<const Rules>(ReadRules());
		rules = current;
		// After all plugins have loaded, so this wins over what they set.
		SetGameSetting("uSPECIALPoints", static_cast<std::uint32_t>(std::max(current->startingPoints, 7.0f)));
		SetGameSetting("fSprintActionPointsDrainMult", current->sprintCost);
		SetGameSetting("fSprintActionPointsEndBase", 1.0f);
		SetGameSetting("fSprintActionPointsEndMult", 0.0f);
		SetGameSetting("fPerceptionCompassBase", 0.0f);
		SetGameSetting("fPerceptionCompassMult", current->compassPerPerception * UNITS_PER_METER);
	}

	// Makes the game forget the results it kept, also those from the save. Setting a stat to what it already is does that
	// for everything that depends on it.
	void Recalculate()
	{
		const auto player = RE::PlayerCharacter::GetSingleton();
		const auto values = RE::ActorValue::GetSingleton();
		const auto current = rules.load();
		if (!player || !values || !current) {
			return;
		}
		RE::ActorValueOwner& owner = *player;
		owner.SetBaseActorValue(*values->endurance, owner.GetBaseActorValue(*values->endurance));
		owner.SetBaseActorValue(*values->strength, owner.GetBaseActorValue(*values->strength));

		const auto agility = owner.GetActorValue(*values->agility);
		const auto perception = owner.GetActorValue(*values->perception);
		REX::INFO("Strength {:g}, Perception {:g}, Endurance {:g}, Agility {:g}: {:g} of {:g} action points, {:g} back per second, sprint {:g} per second, carry weight {:g}, compass {:g} m",
			owner.GetActorValue(*values->strength), perception, owner.GetActorValue(*values->endurance), agility,
			owner.GetActorValue(*values->actionPoints), owner.GetPermanentActorValue(*values->actionPoints),
			current->Refill(agility), current->sprintCost, owner.GetActorValue(*values->carryWeight), current->compassPerPerception * perception);
	}

	const RE::BGSKeyword* Keyword(RE::TESFormID a_id)
	{
		return RE::TESForm::GetFormByID<RE::BGSKeyword>(a_id);
	}

	bool HasKeyword(const RE::BGSKeywordForm& a_keywords, const RE::BGSKeyword* a_keyword)
	{
		for (std::uint32_t i = 0; a_keyword && a_keywords.keywords && i < a_keywords.numKeywords; ++i) {
			if (a_keywords.keywords[i] == a_keyword) {
				return true;
			}
		}
		return false;
	}

	// Goes by the gun itself and not by its attachments, so incendiary rounds don't make a rifle an energy gun.
	bool IsEnergyGun(const RE::TESObjectWEAP& a_gun)
	{
		static const auto laser = Keyword(0x092A84);
		static const auto plasma = Keyword(0x092A85);
		static const auto ballistic = Keyword(0x092A86);
		static const auto explosive = Keyword(0x04C922);
		static const auto physical = RE::TESForm::GetFormByID(0x060A87);
		if (HasKeyword(a_gun, laser) || HasKeyword(a_gun, plasma)) {
			return true;
		}
		// Rocket launchers can do fire damage and lack the ballistic keyword.
		if (HasKeyword(a_gun, ballistic) || HasKeyword(a_gun, explosive)) {
			return false;
		}
		// Flamers, the Cryolator, the Gamma Gun and the like only have a damage type. Physical damage is one too.
		const auto types = a_gun.weaponData.damageTypes;
		return types && std::ranges::any_of(*types, [](const auto& a_type) { return a_type.first != physical && a_type.second.i > 0; });
	}

	RE::BGSObjectInstance EquippedGun(const RE::Actor& a_player)
	{
		// Thrown weapons sit in another equip index.
		static const REL::Relocation<const RE::BGSEquipIndex*> gunIndex{ REL::ID(1148511) };

		if (const auto process = a_player.currentProcess; process && process->middleHigh) {
			const RE::BSAutoLock lock{ process->middleHigh->equippedItemsLock };
			for (const auto& equipped : process->middleHigh->equippedItems) {
				if (equipped.equipIndex.index == gunIndex->index && equipped.item.object && equipped.item.object->IsWeapon()) {
					return equipped.item;
				}
			}
		}
		return RE::BGSObjectInstance{ nullptr, nullptr };
	}

	void UpdateReload(RE::PlayerCharacter& a_player, const RE::ActorValue& a_values, const Rules& a_rules)
	{
		static const RE::BSFixedString VARIABLE{ "ReloadSpeedMult" };
		static float                   written = 0.0f;

		const auto item = EquippedGun(a_player);
		const auto gun = static_cast<const RE::TESObjectWEAP*>(item.object);
		if (!gun) {
			return;
		}
		const auto  instance = static_cast<const RE::TESObjectWEAP::InstanceData*>(item.instanceData.get());
		const auto& data = instance ? *instance : gun->weaponData;
		if (data.type != RE::WEAPON_TYPE::kGun) {
			return;
		}
		RE::IAnimationGraphManagerHolder& graph = a_player;
		float                             now = 0.0f;
		if (!graph.GetGraphVariableFloat(VARIABLE, now)) {
			return;
		}

		const RE::ActorValueOwner& owner = a_player;
		const bool                 energy = IsEnergyGun(*gun);
		const auto                 stat = owner.GetActorValue(energy ? *a_values.intelligence : *a_values.agility);
		const auto                 factor = a_rules.ReloadSpeed(stat, energy ? a_rules.reloadPerIntelligence : a_rules.reloadPerAgility);
		const auto                 plain = data.reloadSpeed * (1.0f + owner.GetActorValue(*a_values.weapReloadSpeedMult));
		const auto                 wanted = plain * factor;

		// Only replaces what the game or this plugin wrote. If something else changes the speed, such as a slower reload
		// from another plugin, that stays.
		const auto same = [](float a_left, float a_right) { return std::abs(a_left - a_right) < 0.0005f; };
		if (same(now, wanted) || (!same(now, plain) && !same(now, written))) {
			return;
		}
		if (graph.SetGraphVariableFloat(VARIABLE, wanted)) {
			written = wanted;
			REX::INFO("{} [{:08X}]: {}, {} {:g}, reload speed {:.2f} x {:.2f}", RE::TESFullName::GetFullName(*gun), gun->GetFormID(),
				energy ? "energy" : "ballistic", energy ? "Intelligence" : "Agility", stat, plain, factor);
		}
	}

	float ArmorOn(const RE::PlayerCharacter& a_player)
	{
		constexpr std::uint32_t SLOTS = 32;

		const auto biped = a_player.biped;  // keeps it alive while we read
		if (!biped || RE::PowerArmor::ActorInPowerArmor(a_player)) {
			return 0.0f;
		}
		std::array<ArmorPiece, SLOTS>         pieces;
		std::array<const RE::TESForm*, SLOTS> seen{};
		std::size_t                           count = 0;
		for (std::uint32_t slot = 0; slot < SLOTS; ++slot) {
			const auto& worn = biped->object[slot].parent;
			if (!worn.object || !worn.object->Is(RE::ENUM_FORM_ID::kARMO)) {
				continue;
			}
			// One piece can fill several slots.
			const auto i = static_cast<std::size_t>(std::ranges::find(seen.begin(), seen.begin() + count, worn.object) - seen.begin());
			if (i == count) {
				const auto instance = static_cast<const RE::TESObjectARMO::InstanceData*>(worn.instanceData.get());
				seen[i] = worn.object;
				pieces[i].rating = static_cast<float>((instance ? *instance : static_cast<const RE::TESObjectARMO*>(worn.object)->armorData).rating);
				++count;
			}
			pieces[i].slots |= 1u << slot;
		}
		return ArmorWorn(std::span{ pieces.data(), count });
	}

	void UpdateArmor(RE::PlayerCharacter& a_player, const RE::ActorValue& a_values, const Rules& a_rules, float a_seconds)
	{
		static float untilCheck = 0.0f;
		static float lastNeeded = 0.0f;
		static float lastEndurance = 0.0f;

		RE::ActorValueOwner& owner = a_player;
		if (untilCheck -= a_seconds; untilCheck <= 0.0f) {
			untilCheck = 0.25f;
			const auto armor = ArmorOn(a_player);
			const auto needed = a_rules.Needed(armor);
			const auto endurance = owner.GetActorValue(*a_values.endurance);
			tooHeavy = a_rules.TooHeavy(endurance, needed);
			if (needed != lastNeeded || endurance != lastEndurance) {
				REX::INFO("armor {:g} needs Endurance {:g} of {:g}: {:g} AP less per second", armor, needed, endurance, tooHeavy.load());
				if (tooHeavy > 0.0f && needed > lastNeeded) {
					const auto text = std::format("This armor is too heavy for you. Endurance {:g} of {:g}.", endurance, needed);
					RE::SendHUDMessage::ShowHUDMessage(text.c_str(), nullptr, true, false);
				}
				lastNeeded = needed;
				lastEndurance = endurance;
			}
		}
		if (tooHeavy <= 0.0f) {
			return;
		}
		const auto refill = Regeneration::WithoutArmor(&a_player, a_values.actionPoints, &a_rules);
		const auto left = owner.GetActorValue(*a_values.actionPoints);
		const auto drain = std::min(Rules::Under(refill, tooHeavy).drain * a_seconds, left);
		if (drain > 0.0f) {
			// How the game charges for holding breath with a scope.
			owner.ModActorValue(RE::ACTOR_VALUE_MODIFIER::kDamage, *a_values.actionPoints, -drain);
		}
	}

	// Runs on the main thread each frame the game isn't paused.
	struct PlayerUpdate
	{
		static void Hook(RE::PlayerCharacter* a_player, float a_seconds)
		{
			original(a_player, a_seconds);
			GameThread::Check("player update");
			const auto current = rules.load();
			const auto values = RE::ActorValue::GetSingleton();
			if (current && values && !a_player->IsDead(false)) {
				UpdateReload(*a_player, *values, *current);
				UpdateArmor(*a_player, *values, *current, a_seconds);
			}
		}

		static inline REL::Relocation<decltype(&Hook)> original;
	};

	// MCM opens from the pause menu and saves each change right away.
	class MenuSink : public RE::BSTEventSink<RE::MenuOpenCloseEvent>
	{
		RE::BSEventNotifyControl ProcessEvent(const RE::MenuOpenCloseEvent& a_event, RE::BSTEventSource<RE::MenuOpenCloseEvent>*) override
		{
			if (!a_event.opening && a_event.menuName == std::string_view{ "PauseMenu" }) {
				GameThread::AddTask("settings", [] {
					LoadSettings();
					Recalculate();
				});
			}
			return RE::BSEventNotifyControl::kContinue;
		}
	};

	bool hooked{ false };

	void Start()
	{
		const auto values = RE::ActorValue::GetSingleton();
		if (!hooked || !values || !LinkEndurance(*values)) {
			return;
		}
		LoadSettings();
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
		case F4SE::MessagingInterface::kPostLoadGame:
		case F4SE::MessagingInterface::kNewGame:
			Recalculate();
			break;
		default:
			break;
		}
	}
}

// See include/DerivedStatsAPI.h.
extern "C" __declspec(dllexport) float DerivedStats_ArmorNeeded(const RE::TESForm* a_armor, const RE::TBO_InstanceData* a_instance, bool* a_fullSet)
{
	const auto armor = a_armor && a_armor->Is(RE::ENUM_FORM_ID::kARMO) ? static_cast<const RE::TESObjectARMO*>(a_armor) : nullptr;
	const auto current = rules.load();
	static const auto powerArmor = Keyword(0x04D8A1);
	if (!armor || !current || current->refillPerMissing <= 0.0f || HasKeyword(*armor, powerArmor)) {
		return 0.0f;
	}
	const auto parts = PartsCovered(armor->bipedModelData.bipedObjectSlots);
	if (parts == 0) {
		return 0.0f;
	}
	if (a_fullSet) {
		*a_fullSet = parts < ARMOR_PARTS.size();
	}
	const auto instance = static_cast<const RE::TESObjectARMO::InstanceData*>(a_instance);
	return current->Needed(static_cast<float>((instance ? *instance : armor->armorData).rating));
}

// F4SE 0.6.23 loads a plugin only if it exports F4SEPlugin_Query as well as F4SEPlugin_Load.
F4SE_PLUGIN_QUERY(const F4SE::QueryInterface* a_f4se, F4SE::PluginInfo* a_info)
{
	a_info->infoVersion = F4SE::PluginInfo::kVersion;
	a_info->name = "DerivedStats";
	a_info->version = 1;
	return !a_f4se->IsEditor() && a_f4se->RuntimeVersion() == F4SE::RUNTIME_1_10_163;
}

F4SE_PLUGIN_LOAD(const F4SE::LoadInterface* a_f4se)
{
	if (a_f4se->IsEditor() || a_f4se->RuntimeVersion() != F4SE::RUNTIME_1_10_163) {
		return false;
	}
	Startup::Init(a_f4se, { .trampoline = true, .trampolineSize = 256 });

	// Now, while nothing else runs these functions yet. Until Start() they do what they always did.
	if (AsExpected<MaxActionPoints>() && AsExpected<CarryWeight>() && AsExpected<Regeneration>()) {
		Install<MaxActionPoints>();
		Install<CarryWeight>();
		Install<Regeneration>();
		hooked = true;
	} else {
		REX::ERROR("nothing was changed; the stats are those of the base game");
	}
	return F4SE::GetMessagingInterface()->RegisterListener(OnMessage);
}
