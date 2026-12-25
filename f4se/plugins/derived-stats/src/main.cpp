#include "Rules.h"

#include <Startup.h>

// How 1.10.163 works out these stats, read from a disassembly of Fallout4.exe:
//   0x65DA30 gives an actor's maximum action points, 60 + 10 x Agility.
//   0x65DA90 gives an actor's carry weight, 200 + 10 x Strength.
//   0xDF66C0 gives how much of a value comes back each second. For action points that is a share of the maximum (6% for
//            humans), times 0.75 in combat, so a bigger maximum would also refill faster.
//   Results are kept until a value they depend on changes. Every value has a list of those that depend on it, and
//   Endurance's list has only health on it.
//   The cost of sprinting and the range of enemies on the compass come from game settings.
namespace
{
	// MCM's own layout: shipped defaults, then what the player changed. Works without MCM.
	constexpr const char* DEFAULTS_FILE{ ".\\Data\\MCM\\Config\\DerivedStats\\settings.ini" };
	constexpr const char* SETTINGS_FILE{ ".\\Data\\MCM\\Settings\\DerivedStats.ini" };

	constexpr float UNITS_PER_METER{ 70.0f };

	// The game can ask for a stat on any thread, so changed settings replace the whole set at once.
	std::atomic<std::shared_ptr<const Rules>> rules;  // null until the plugin is ready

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
		result.poolBase = Read("ActionPoints", "fPoolBase", result.poolBase, 1000.0f);
		result.poolPerEndurance = Read("ActionPoints", "fPoolPerEndurance", result.poolPerEndurance, 100.0f);
		result.refillBase = Read("ActionPoints", "fRefillBase", result.refillBase, 100.0f);
		result.refillPerAgility = Read("ActionPoints", "fRefillPerAgility", result.refillPerAgility, 100.0f);
		result.sprintCost = Read("ActionPoints", "fSprintCost", result.sprintCost, 100.0f);
		result.carryBase = Read("CarryWeight", "fBase", result.carryBase, 10000.0f);
		result.carryPerStrength = Read("CarryWeight", "fPerStrength", result.carryPerStrength, 1000.0f);
		result.carryPerEndurance = Read("CarryWeight", "fPerEndurance", result.carryPerEndurance, 1000.0f);
		result.compassPerPerception = Read("Compass", "fPerPerception", result.compassPerPerception, 100.0f);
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
			if (!current) {
				return original(a_owner, a_info);
			}
			const auto values = RE::ActorValue::GetSingleton();
			return current->Carry(a_owner->GetActorValue(*values->strength), a_owner->GetActorValue(*values->endurance));
		}

		static inline decltype(&Hook) original{ nullptr };
	};

	struct Regeneration
	{
		static constexpr std::uint64_t                ID{ 301180 };
		static constexpr std::array<std::uint8_t, 6> START{ 0x48, 0x8B, 0xC4, 0x53, 0x55, 0x57 };

		static float Hook(RE::Actor* a_actor, const RE::ActorValueInfo* a_info)
		{
			const auto perSecond = original(a_actor, a_info);
			const auto values = RE::ActorValue::GetSingleton();
			if (perSecond <= 0.0f || !values || a_info != values->actionPoints || !a_actor || a_actor != RE::PlayerCharacter::GetSingleton()) {
				return perSecond;
			}
			const auto current = rules.load();
			if (!current) {
				return perSecond;
			}
			const RE::ActorValueOwner& owner = *a_actor;
			// The same two values the game multiplies. The base rate leaves out chems and perks, so those still count.
			return perSecond * current->RefillFactor(
								   owner.GetActorValue(*values->agility),
								   owner.GetPermanentActorValue(*values->actionPoints),
								   owner.GetBaseActorValue(*values->restoreAPRate));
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
			!Dependents{ *a_values.strength }.Has(a_values.carryWeight) || endurance.count + 3 > Dependents::MAX) {
			REX::ERROR("the list of stats that depend on Endurance is not as expected, so nothing was changed");
			return false;
		}
		endurance.Add(a_values.actionPoints);
		endurance.Add(a_values.fatigueAPMax);
		endurance.Add(a_values.carryWeight);
		return true;
	}

	void SetGameSetting(std::string_view a_name, float a_value)
	{
		const auto settings = RE::GameSettingCollection::GetSingleton();
		if (const auto setting = settings ? settings->GetSetting(a_name) : nullptr) {
			setting->SetFloat(a_value);
		} else {
			REX::ERROR("the game setting {} is missing", a_name);
		}
	}

	void LoadSettings()
	{
		const auto current = std::make_shared<const Rules>(ReadRules());
		rules = current;
		// After all plugins have loaded, so this wins over what they set.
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

		const auto agility = owner.GetActorValue(*values->agility);
		const auto perception = owner.GetActorValue(*values->perception);
		REX::INFO("Strength {:g}, Perception {:g}, Endurance {:g}, Agility {:g}: {:g} of {:g} action points, {:g} back per second, sprint {:g} per second, carry weight {:g}, compass {:g} m",
			owner.GetActorValue(*values->strength), perception, owner.GetActorValue(*values->endurance), agility,
			owner.GetActorValue(*values->actionPoints), owner.GetPermanentActorValue(*values->actionPoints),
			current->Refill(agility), current->sprintCost, owner.GetActorValue(*values->carryWeight), current->compassPerPerception * perception);
	}

	// MCM opens from the pause menu and saves each change right away.
	class MenuSink : public RE::BSTEventSink<RE::MenuOpenCloseEvent>
	{
		RE::BSEventNotifyControl ProcessEvent(const RE::MenuOpenCloseEvent& a_event, RE::BSTEventSource<RE::MenuOpenCloseEvent>*) override
		{
			if (!a_event.opening && a_event.menuName == std::string_view{ "PauseMenu" }) {
				F4SE::GetTaskInterface()->AddTask([] {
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
