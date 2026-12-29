#include "Companion.h"
#include "Counter.h"
#include "Crosshair.h"
#include "Implant.h"
#include "Vitals.h"
#include "Messages.h"
#include "Prompts.h"
#include "Parts.h"

#include <GameThread.h>
#include <Startup.h>

#include <atomic>
#include <cstdio>
#include <format>
#include <filesystem>
#include <mutex>
#include <string>

namespace
{
	struct Settings
	{
		bool counter{ true };
		bool ammoName{ true };
		bool vitals{ true };
		bool messages{ true };
		bool prompts{ true };
		bool companions{ true };
	} settings;  // read once, before the HUD exists

	const RE::BGSEquipIndex& GunIndex()
	{
		static const REL::Relocation<const RE::BGSEquipIndex*> index{ REL::ID(1148511) };
		return *index;
	}

	std::mutex  ammoLock;
	std::string ammoName;  // of the loaded ammo, empty without a gun

	std::mutex                  followersLock;
	std::vector<Draw::Follower> followers;
	std::uint32_t               stimpaks{ 0 };      // the player's
	std::atomic<bool>           inFight{ false };
	std::atomic<bool>           showFollowers{ true };  // MCM's switch

	std::atomic<float> healthShare{ 1.0f };  // of the most the player can have now
	std::atomic<bool>  weaponOut{ false };
	std::atomic<bool>  gameCrosshair{ false };  // MCM's switch
	std::atomic<bool>  needsModules{ true };   // MCM's switch
	std::atomic<bool>  inPowerArmor{ false };
	std::atomic<std::uint32_t> fitted{ 0 };     // the modules in the implant's slots, for the HUD's thread
	std::mutex                 implantLock;
	Implant::State             implant;         // kept in the save
	constexpr int              SLOTS{ 2 };      // FieldHUD.ini can change it
	int                        slots{ SLOTS };  // read once, before the HUD exists

	std::atomic<bool> swapAnywhere{ false };  // MCM's switch

	// Swapping is for the base: without a main base chosen yet, any settlement counts. Never in a fight.
	bool CanSwap()
	{
		const auto player = RE::PlayerCharacter::GetSingleton();
		return player && !player->IsInCombat() && (swapAnywhere || RE::Workshop::FindNearestValidWorkshop(*player));
	}

	std::string AmmoName()
	{
		const std::scoped_lock lock{ ammoLock };
		return ammoName;
	}

	void SetImplant(const Implant::State& a_state)
	{
		implant = a_state;
		fitted = a_state.fitted;
	}

	// For tests only, and not shipped: "navigation=1" under [Modules] in FieldHUD-dev.ini finds and fits a module if a
	// slot is free ("iSlots" there gives more), and "=0" takes it away. What it sets is saved like any other.
	void ReadTestModules()
	{
		constexpr auto  FILE{ ".\\Data\\F4SE\\Plugins\\FieldHUD-dev.ini" };
		std::error_code error;
		if (!std::filesystem::exists(FILE, error)) {
			return;
		}
		const auto room = static_cast<int>(REX::W32::GetPrivateProfileIntA("Modules", "iSlots", slots, FILE));
		const std::scoped_lock lock{ implantLock };
		const auto             now = Implant::Changed(implant, [](const char* a_name) {
			return static_cast<int>(REX::W32::GetPrivateProfileIntA("Modules", a_name, -1, ".\\Data\\F4SE\\Plugins\\FieldHUD-dev.ini"));
		}, room);
		if (now != implant) {
			SetImplant(now);
			REX::INFO("test file: modules found {}, fitted {}", now.found, now.fitted);
		}
	}

	constexpr std::uint32_t RECORD{ 'MODS' };

	void Save(const F4SE::SerializationInterface* a_save)
	{
		const std::scoped_lock lock{ implantLock };
		if (!a_save->OpenRecord(RECORD, 1) || !a_save->WriteRecordData(implant.found) || !a_save->WriteRecordData(implant.fitted)) {
			REX::ERROR("could not save the implant's modules");
		}
	}

	void Load(const F4SE::SerializationInterface* a_save)
	{
		std::uint32_t type = 0, version = 0, length = 0;
		while (a_save->GetNextRecordInfo(type, version, length)) {
			Implant::State read;
			if (type == RECORD && version == 1 && a_save->ReadRecordData(read.found) == sizeof(read.found) &&
				a_save->ReadRecordData(read.fitted) == sizeof(read.fitted)) {
				read.found &= Implant::MODULES;
				read.fitted &= read.found;
				const std::scoped_lock lock{ implantLock };
				SetImplant(read);
				REX::INFO("modules in this save: found {}, fitted {}", read.found, read.fitted);
			}
		}
	}

	double Share(RE::Actor& a_actor, const RE::ActorValueInfo& a_value)
	{
		const float most = a_actor.GetPermanentActorValue(a_value) + a_actor.GetModifier(RE::ACTOR_VALUE_MODIFIER::kTemporary, a_value);
		return most > 0.0f ? std::clamp(a_actor.GetActorValue(a_value) / most, 0.0f, 1.0f) : 1.0;
	}

	void ReadFollowers(RE::PlayerCharacter& a_player)
	{
		std::vector<Draw::Follower> found;
		const auto                  values = RE::ActorValue::GetSingleton();
		const auto                  lists = RE::ProcessLists::GetSingleton();
		if (values && values->health && values->actionPoints && lists) {
			const auto robot = RE::TESForm::GetFormByID<RE::BGSKeyword>(0x0002CB73);  // ActorTypeRobot
			for (const auto& handle : lists->highActorHandles) {
				const auto actor = handle.get();
				// The flag Papyrus IsPlayerTeammate reads.
				if (!actor || (actor->niFlags.flags & (1u << 26)) == 0 || actor->IsDead(false)) {
					continue;
				}
				const auto name = actor->GetDisplayFullName();
				found.push_back({ name ? name : "", Share(*actor, *values->health), Share(*actor, *values->actionPoints),
					robot && actor->HasKeyword(robot) });
				if (found.size() == Draw::Companions::MOST) {
					break;
				}
			}
		}
		const auto             stimpak = RE::TESForm::GetFormByID<RE::AlchemyItem>(0x00023736);
		const auto             carried = stimpak && !found.empty() ? a_player.GetInventoryObjectCount(stimpak) : 0;
		const std::scoped_lock lock{ followersLock };
		followers = std::move(found);
		stimpaks = carried;
	}

	// Runs each frame the game isn't paused, as part of the player's own update, so the player is read at a fixed
	// moment. This isn't the HUD's thread, so it only leaves the values for the HUD to pick up. The thread check in the log says
	// "elsewhere" for it, because the game updates the player on a worker thread.
	struct PlayerUpdate
	{
		static void Hook(RE::PlayerCharacter* a_player, float a_delta)
		{
			original(a_player, a_delta);
			GameThread::Check("player values");
			weaponOut = a_player->GetWeaponMagicDrawn();

			if (const auto values = RE::ActorValue::GetSingleton(); values && values->health && values->actionPoints) {
				const float now = a_player->GetActorValue(*values->health);
				const float most = a_player->GetPermanentActorValue(*values->health) + a_player->GetModifier(RE::ACTOR_VALUE_MODIFIER::kTemporary, *values->health);
				healthShare = most > 0.0f ? now / most : 1.0f;
			}

			constexpr float CHECK_SECONDS{ 0.25f };
			static float    age{ 0.0f };
			if (age += a_delta; age < CHECK_SECONDS) {
				return;
			}
			age = 0.0f;
			inPowerArmor = RE::PowerArmor::ActorInPowerArmor(*a_player);
			ReadTestModules();
			inFight = a_player->IsInCombat();
			ReadFollowers(*a_player);
			const auto             ammo = a_player->GetCurrentAmmo(GunIndex());
			const auto             name = ammo ? Text::AmmoName(RE::TESFullName::GetFullName(*ammo)) : std::string{};
			const std::scoped_lock lock{ ammoLock };
			ammoName = name;
		}

		static inline REL::Relocation<decltype(&Hook)> original;
	};

	// Runs each time the HUD updates, on the thread that may touch it.
	struct AdvanceMovie
	{
		static void Hook(RE::HUDMenu* a_menu, float a_seconds, std::uint64_t a_time)
		{
			original(a_menu, a_seconds, a_time);

			static Draw::Counter counter;
			static Draw::Vitals  vitals;
			static Draw::Messages messages;
			static Draw::Prompts prompts;
			static bool          showsPrompts{ false };
			static Draw::Crosshair crosshair;
			static bool            showsCrosshair{ false };
			static const void*   movie{ nullptr };
			static bool          showsCounter{ false };
			static bool          showsVitals{ false };
			static bool          showsMessages{ false };
			static Draw::Companions companions;
			static bool             showsCompanions{ false };

			if (movie != a_menu->uiMovie.get()) {
				movie = a_menu->uiMovie.get();
				showsCounter = settings.counter;
				showsVitals = settings.vitals;
				showsMessages = settings.messages;
				showsCompanions = settings.companions;
				showsPrompts = settings.prompts;
				showsCrosshair = true;
			}
			const std::uint32_t has = needsModules && !inPowerArmor ? Implant::BASE | fitted : Implant::ALL;
			static Draw::Parts parts;
			parts.Update(*a_menu, has);
			if (showsCounter) {
				showsCounter = counter.Update(*a_menu, settings.ammoName ? AmmoName() : "", has & Implant::kAmmoName, has & Implant::kMagazines);
			}
			if (showsVitals) {
				showsVitals = vitals.Update(*a_menu, a_seconds, healthShare, has & Implant::kVitals);
			}
			if (showsCompanions) {
				const std::scoped_lock lock{ followersLock };
				showsCompanions = companions.Update(*a_menu, a_seconds, followers, stimpaks, inFight, showFollowers && (has & Implant::kVitals));
			}
			if (showsMessages) {
				showsMessages = messages.Update(*a_menu, a_seconds, has & Implant::kMessages);
			}
			if (showsPrompts) {
				showsPrompts = prompts.Update(*a_menu, has & Implant::kPrompts, has & Implant::kLoot);
			}
			if (showsCrosshair) {
				showsCrosshair = crosshair.Update(*a_menu, gameCrosshair, weaponOut, has & Implant::kPrompts);
			}
		}

		static inline REL::Relocation<decltype(&Hook)> original;
	};

	bool ReadSwitch(const char* a_section, const char* a_name)
	{
		return REX::W32::GetPrivateProfileIntA(a_section, a_name, 1, ".\\Data\\F4SE\\Plugins\\FieldHUD.ini") != 0;
	}

	// MCM's own layout: shipped defaults, then what the player changed. Works without MCM.
	void ReadMenuSettings()
	{
		const auto read = [](const char* a_section, const char* a_name, int a_default) {
			const auto shipped = static_cast<std::int32_t>(REX::W32::GetPrivateProfileIntA(a_section, a_name, a_default, ".\\Data\\MCM\\Config\\FieldHUD\\settings.ini"));
			return REX::W32::GetPrivateProfileIntA(a_section, a_name, shipped, ".\\Data\\MCM\\Settings\\FieldHUD.ini") != 0;
		};
		gameCrosshair = read("Crosshair", "bGameCrosshair", 0);
		needsModules = read("Gear", "bByGear", 1);  // the name from before modules, so that a choice made then stays
		swapAnywhere = read("Implant", "bSwapAnywhere", 0);
		showFollowers = read("Companion", "bShow", 1);
	}

	// MCM opens from the pause menu and saves each change right away.
	class MenuSink : public RE::BSTEventSink<RE::MenuOpenCloseEvent>
	{
		RE::BSEventNotifyControl ProcessEvent(const RE::MenuOpenCloseEvent& a_event, RE::BSTEventSource<RE::MenuOpenCloseEvent>*) override
		{
			if (!a_event.opening && a_event.menuName == std::string_view{ "PauseMenu" }) {
				ReadMenuSettings();
			}
			return RE::BSEventNotifyControl::kContinue;
		}
	};

	void OnMessage(F4SE::MessagingInterface::Message* a_message)
	{
		if (a_message->type == F4SE::MessagingInterface::kPostLoad) {
			REL::Relocation<std::uintptr_t> vtable{ RE::HUDMenu::VTABLE[0] };
			AdvanceMovie::original = vtable.write_vfunc(4, AdvanceMovie::Hook);
			REL::Relocation<std::uintptr_t> player{ RE::PlayerCharacter::VTABLE[0] };
			PlayerUpdate::original = player.write_vfunc(0xCF, PlayerUpdate::Hook);
		} else if (a_message->type == F4SE::MessagingInterface::kGameDataReady) {
			static MenuSink sink;
			static bool     listening = false;
			if (const auto ui = RE::UI::GetSingleton(); ui && a_message->data && !listening) {
				ui->RegisterSink(&sink);
				listening = true;
			}
		}
	}
}

// For the inventory panel, see ImplantAPI.h.
extern "C" __declspec(dllexport) void Implant_State(void (*a_receive)(void*, const char*), void* a_context)
{
	std::string modules;
	{
		const std::scoped_lock lock{ implantLock };
		for (std::size_t i = 0; i < Implant::LIST.size(); ++i) {
			const auto& module = Implant::LIST[i];
			if (implant.found & module.gives) {
				modules += std::format("{}{{\"id\":{},\"name\":\"{}\",\"what\":\"{}\",\"fitted\":{}}}", modules.empty() ? "" : ",",
					i + 1, module.title, module.what, (implant.fitted & module.gives) != 0);
			}
		}
	}
	const auto json = std::format("{{\"on\":{},\"slots\":{},\"swap\":{},\"modules\":[{}]}}", needsModules.load(), slots, CanSwap(), modules);
	a_receive(a_context, json.c_str());
}

extern "C" __declspec(dllexport) bool Implant_Command(const char* a_name, const char* a_text)
{
	int out = 0, in = 0;
	if (!a_name || !a_text || std::string_view{ a_name } != "swap" || std::sscanf(a_text, "%d %d", &out, &in) != 2) {
		return false;
	}
	if (CanSwap()) {
		const std::scoped_lock lock{ implantLock };
		auto next = implant;
		if (Implant::Swap(next, out, in, slots)) {
			SetImplant(next);
			REX::INFO("modules swapped: fitted {}", next.fitted);
		}
	}
	return true;
}

// F4SE 0.6.23 loads a plugin only if it exports F4SEPlugin_Query as well as F4SEPlugin_Load.
F4SE_PLUGIN_QUERY(const F4SE::QueryInterface* a_f4se, F4SE::PluginInfo* a_info)
{
	a_info->infoVersion = F4SE::PluginInfo::kVersion;
	a_info->name = "FieldHUD";
	a_info->version = 2;
	return !a_f4se->IsEditor() && a_f4se->RuntimeVersion() == F4SE::RUNTIME_1_10_163;
}

F4SE_PLUGIN_LOAD(const F4SE::LoadInterface* a_f4se)
{
	if (a_f4se->IsEditor() || a_f4se->RuntimeVersion() != F4SE::RUNTIME_1_10_163) {
		return false;
	}
	Startup::Init(a_f4se);
	settings.counter = ReadSwitch("AmmoCounter", "bEnabled");
	settings.ammoName = ReadSwitch("AmmoCounter", "bAmmoName");
	settings.vitals = ReadSwitch("Vitals", "bEnabled");
	settings.messages = ReadSwitch("Messages", "bEnabled");
	settings.prompts = ReadSwitch("Prompts", "bEnabled");
	settings.companions = ReadSwitch("Companion", "bEnabled");
	slots = static_cast<int>(REX::W32::GetPrivateProfileIntA("Implant", "iSlots", SLOTS, ".\\Data\\F4SE\\Plugins\\FieldHUD.ini"));
	ReadMenuSettings();
	const auto save = F4SE::GetSerializationInterface();
	save->SetUniqueID('IMHD');
	save->SetSaveCallback(Save);
	save->SetLoadCallback(Load);
	save->SetRevertCallback([](const F4SE::SerializationInterface*) {
		const std::scoped_lock lock{ implantLock };
		SetImplant({});
	});
	return F4SE::GetMessagingInterface()->RegisterListener(OnMessage);
}
