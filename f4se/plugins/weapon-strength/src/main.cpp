#include <SettingNumber.h>
#include "GunHandling.h"
#include "Handling.h"
#include "Sights.h"

#include <GunFamilies.h>
#include <GameThread.h>
#include <Startup.h>

// How 1.10.163 handles a gun, read from a disassembly of Fallout4.exe:
//   Every equipped gun has an AimModel of its own, which knows who holds it.
//   0x8429A0 adds the kick of a shot to targetRecoilHead and limits its first part to 5 degrees.
//   0x842C40 gives the widest and the narrowest cone of fire. Shots, the crosshair and one other function ask for it.
//   0x661430 gives the sway in a scope, from 0 to 1. It only counts while the scope overlay is open, so there is none
//            with iron sights or see-through scopes. That is why this plugin has a sway of its own.
//   Actor::ModifyMovementData gets how far the actor turns this frame. The game adds recoil to that turn too.
//   hkbClipGenerator::generate (0x18AB6F0) makes the pose of an animation at m_localTime. update moves that time along
//            and sends the events, so a pose can be held without the animation graph noticing.
namespace
{
	constexpr std::string_view PLUGIN_FILE{ "WeaponStrength.esp" };
	constexpr RE::TESFormID    HEAVY_AMMO_ID{ 0x800 };
	constexpr RE::TESFormID    MAGNUM_AMMO_ID{ 0x801 };
	constexpr RE::TESFormID    ALL_GUNS_PERKS_ID{ 0x802 };
	constexpr RE::TESFormID    LONG_GUNS_PERKS_ID{ 0x803 };

	constexpr std::string_view GAME_FILE{ "Fallout4.esm" };
	constexpr RE::TESFormID    HEAVY_GUN_ID{ 0x04A0A3 };
	constexpr RE::TESFormID    RIFLE_ID{ 0x04A0A1 };
	constexpr RE::TESFormID    BALLISTIC_ID{ 0x092A86 };
	constexpr RE::TESFormID    SHOTGUN_ID{ 0x226454 };

	// MCM's own layout: shipped defaults, then what the player changed. Works without MCM.
	constexpr const char* DEFAULTS_FILE{ ".\\Data\\MCM\\Config\\WeaponStrength\\settings.ini" };
	constexpr const char* SETTINGS_FILE{ ".\\Data\\MCM\\Settings\\WeaponStrength.ini" };

	// Power armor sets Strength to 11 in the base game.
	constexpr float POWER_ARMOR_STRENGTH{ 11.0f };

	// Filled once, before any save loads, and only read after that.
	std::unordered_map<RE::TESFormID, std::string> familyByGun;
	std::unordered_set<const RE::TESForm*>         heavyAmmo;
	std::unordered_set<const RE::TESForm*>         magnumAmmo;
	std::vector<RE::BGSPerk*>                      allGunsPerks;
	std::vector<RE::BGSPerk*>                      longGunsPerks;
	const RE::BGSKeyword*                          heavyGun{ nullptr };
	const RE::BGSKeyword*                          rifle{ nullptr };

	// Main thread only.
	struct Settings
	{
		Penalties                              penalties;
		float                                  crouched{ 0.5f };
		bool                                   message{ true };
		bool                                   steadySights{ true };
		float                                  idleSway{ 0.0f };  // degrees, for every gun and any Strength
		std::unordered_map<std::string, float> needed;

		static float Read(const char* a_section, const char* a_name, float a_default, float a_max)
		{
			float value = a_default;
			for (const auto file : { DEFAULTS_FILE, SETTINGS_FILE }) {
				std::array<char, 32> text{};
				REX::W32::GetPrivateProfileStringA(a_section, a_name, "", text.data(), static_cast<std::uint32_t>(text.size()), file);
				const auto end = text.data() + std::strlen(text.data());
				if (end == text.data()) {
					continue;
				}
				if (!SettingNumber::Read(text.data(), a_max, value)) {
					REX::WARN("[{}] {} must be a number from 0 to {}, so {} is used", a_section, a_name, a_max, value);
				}
			}
			return value;
		}

		void Load()
		{
			penalties.recoil = Read("Penalty", "fRecoil", 35.0f, 1000.0f) / 100.0f;
			penalties.recoilAimed = Read("Penalty", "fRecoilAimed", 60.0f, 1000.0f) / 100.0f;
			penalties.spread = Read("Penalty", "fSpread", 20.0f, 1000.0f) / 100.0f;
			penalties.driftDegrees = Read("Penalty", "fSway", 0.4f, 10.0f);
			penalties.maxMissing = Read("Penalty", "fMaxMissing", 5.0f, 10.0f);
			crouched = Read("Penalty", "fSwayCrouched", 50.0f, 100.0f) / 100.0f;
			penalties.maxBonus = Read("Bonus", "fMaxBonus", 15.0f, 90.0f) / 100.0f;
			message = Read("General", "bMessage", 1.0f, 1.0f) != 0.0f;
			steadySights = Read("Sights", "bSteady", 1.0f, 1.0f) != 0.0f;
			idleSway = Read("Sights", "fIdleSway", 0.0f, 10.0f);

			constexpr std::array<std::pair<const char*, float>, 9> defaults{ {
				{ "pistol", 2.0f },
				{ "smg", 3.0f },
				{ "magnum", 4.0f },
				{ "assault", 4.0f },
				{ "bolt", 5.0f },
				{ "shotgun", 5.0f },
				{ "semi", 6.0f },
				{ "lmg", 7.0f },
				{ "heavy", 8.0f },
			} };
			needed.clear();
			for (const auto& [name, value] : defaults) {
				needed.emplace(name, Read("Needed", std::format("f_{}", name).c_str(), value, 20.0f));
			}
			REX::INFO("first missing point: recoil +{:g} from the hip and +{:g} aimed, spread +{:g}, sway {:g} degrees; at most {:g} points; bonus up to {:g}",
				penalties.recoil, penalties.recoilAimed, penalties.spread, penalties.driftDegrees, penalties.maxMissing, penalties.maxBonus);
			REX::INFO("sights: {}, sway of every gun {:g} degrees", steadySights ? "held still" : "moved by each gun's own animation", idleSway);
		}
	};
	Settings settings;

	// How the gun in the player's hands handles right now. Shots and movement can run on other threads.
	struct Shared
	{
		std::atomic<float> recoil{ 1.0f };
		std::atomic<float> spread{ 1.0f };
		std::atomic<float> scopeSway{ 1.0f };
		std::atomic<float> drift{ 0.0f };  // degrees, 0 while not aiming
		std::atomic<bool>  steadySights{ false };
	};
	Shared current;

	bool Has(const RE::BGSKeywordForm* a_keywords, const RE::BGSKeyword* a_keyword)
	{
		return a_keywords && a_keywords->keywords && a_keyword &&
		       std::ranges::contains(std::span{ a_keywords->keywords, a_keywords->numKeywords }, a_keyword);
	}

	// Which line of [Needed] in the settings applies.
	std::string_view TypeOf(const RE::TESObjectWEAP& a_gun, const RE::TESObjectWEAP::InstanceData& a_data, const RE::TESAmmo* a_ammo)
	{
		const auto found = familyByGun.find(a_gun.GetFormID());
		if (found != familyByGun.end()) {
			const std::string_view family = found->second;
			if (family == "pistol") {
				return magnumAmmo.contains(a_ammo) || heavyAmmo.contains(a_ammo) ? "magnum" : family;
			}
			return heavyAmmo.contains(a_ammo) ? "heavy" : family;
		}
		// Energy weapons, launchers and the like have no family.
		if (Has(a_data.keywords, heavyGun) || Has(&a_gun, heavyGun)) {
			return "heavy";
		}
		return Has(a_data.keywords, rifle) || Has(&a_gun, rifle) ? "assault" : "pistol";
	}

	float PerkRanks(const std::vector<RE::BGSPerk*>& a_perks, RE::PlayerCharacter& a_player)
	{
		float ranks = 0.0f;
		for (const auto perk : a_perks) {
			ranks += static_cast<float>(a_player.GetPerkRank(perk));
		}
		return ranks;
	}

	// a_ammo is the round in the gun, or null to go by the gun itself.
	float Needed(const RE::TESObjectWEAP& a_gun, const RE::TESObjectWEAP::InstanceData& a_data, const RE::TESAmmo* a_ammo)
	{
		const auto player = RE::PlayerCharacter::GetSingleton();
		if (!player || a_data.type.get() != RE::WEAPON_TYPE::kGun) {
			return 0.0f;
		}
		const auto type = TypeOf(a_gun, a_data, a_ammo ? a_ammo : a_data.ammo);
		const auto found = settings.needed.find(std::string(type));
		const auto base = found != settings.needed.end() ? found->second : 0.0f;
		if (base <= 0.0f) {
			return 0.0f;
		}
		float less = PerkRanks(allGunsPerks, *player);
		if (GunHandling::LongGun(type)) {
			less += PerkRanks(longGunsPerks, *player);
		}
		return GunHandling::Requirement(base, less);
	}

	const RE::TESObjectWEAP::InstanceData& DataOf(const RE::TESObjectWEAP& a_gun, const RE::TBO_InstanceData* a_instance)
	{
		return a_instance ? *static_cast<const RE::TESObjectWEAP::InstanceData*>(a_instance) : a_gun.weaponData;
	}

	// Thrown weapons sit in another equip index.
	const RE::BGSEquipIndex& GunIndex()
	{
		static const REL::Relocation<const RE::BGSEquipIndex*> index{ REL::ID(1148511) };
		return *index;
	}

	RE::BGSObjectInstance EquippedGun(const RE::Actor& a_player)
	{
		const auto process = a_player.currentProcess;
		if (process && process->middleHigh) {
			const RE::BSAutoLock lock{ process->middleHigh->equippedItemsLock };
			for (const auto& equipped : process->middleHigh->equippedItems) {
				if (equipped.equipIndex.index == GunIndex().index && equipped.item.object && equipped.item.object->IsWeapon()) {
					return equipped.item;
				}
			}
		}
		return RE::BGSObjectInstance{ nullptr, nullptr };
	}

	float StrengthOf(RE::PlayerCharacter& a_player)
	{
		const auto values = RE::ActorValue::GetSingleton();
		const auto strength = values && values->strength ? a_player.GetActorValue(*values->strength) : 0.0f;
		return RE::PowerArmor::ActorInPowerArmor(a_player) ? std::max(strength, POWER_ARMOR_STRENGTH) : strength;
	}

	bool IsAiming(const RE::PlayerCharacter& a_player)
	{
		const auto vats = RE::VATS::GetSingleton();
		return (a_player.gunState == RE::GUN_STATE::kSighted || a_player.gunState == RE::GUN_STATE::kFireSighted) &&
		       vats && vats->mode.get() == RE::VATS::VATS_MODE_ENUM::kNone;
	}

	// Says in the corner of the screen why the gun handles badly, and logs what changed.
	void Report(const RE::TESObjectWEAP* a_gun, float a_strength, float a_needed, const Handling& a_handling)
	{
		using Reported = std::tuple<const RE::TESObjectWEAP*, float, float>;
		static Reported last{};
		const Reported  now{ a_gun, a_strength, a_needed };
		const auto      before = std::exchange(last, now);
		if (before == now || !a_gun) {
			return;
		}
		REX::INFO("{} [{:08X}]: Strength {:g} of {:g}, recoil x{:.2f} from the hip and x{:.2f} aimed, spread x{:.2f}, sway {:.2f} degrees, scope sway x{:.2f}",
			RE::TESFullName::GetFullName(*a_gun), a_gun->GetFormID(), a_strength, a_needed, a_handling.recoil, a_handling.recoilAimed, a_handling.spread, a_handling.driftDegrees, a_handling.scopeSway);
		if (settings.message && a_strength < a_needed && std::get<0>(before) != a_gun) {
			const auto text = std::format("Too weak to handle this gun well. Strength {:g} of {:g}.", a_strength, a_needed);
			RE::SendHUDMessage::ShowHUDMessage(text.c_str(), nullptr, true, false);
		}
	}

	void Refresh(RE::PlayerCharacter& a_player)
	{
		// Optional, resolved after plugin loading. Keep the existing recoil hook and drift source.
		using Scale = float (*)();
		static auto prone = REX::W32::GetModuleHandleA("Prone.dll");
		static auto swayScale = prone ? reinterpret_cast<Scale>(REX::W32::GetProcAddress(prone, "Prone_Sway")) : nullptr;
		static auto recoilScale = prone ? reinterpret_cast<Scale>(REX::W32::GetProcAddress(prone, "Prone_Recoil")) : nullptr;
		const float steady = swayScale ? swayScale() : 1.0f;
		const auto item = EquippedGun(a_player);
		const auto gun = item.object ? static_cast<const RE::TESObjectWEAP*>(item.object) : nullptr;

		Handling handling;
		float    strength = 0.0f;
		float    needed = 0.0f;
		if (gun) {
			strength = StrengthOf(a_player);
			needed = Needed(*gun, DataOf(*gun, item.instanceData.get()), a_player.GetCurrentAmmo(GunIndex()));
			handling = settings.penalties.For(strength, needed);
		}
		const bool aiming = IsAiming(a_player);
		current.recoil = (aiming ? handling.recoilAimed : handling.recoil) * (recoilScale ? recoilScale() : 1.0f);
		current.spread = handling.spread;
		current.scopeSway = handling.scopeSway * steady;
		current.steadySights = settings.steadySights;
		const float drift = GunHandling::Drift(gun && aiming, settings.idleSway, handling.driftDegrees, a_player.IsSneaking(), settings.crouched);
		current.drift = drift * steady;
		Report(needed > 0.0f ? gun : nullptr, strength, needed, handling);

		// The game decides when a gun counts as aimed, so the log shows that the sway really started.
		static float lastDrift{ 0.0f };
		if (std::exchange(lastDrift, drift) != drift && drift > 0.0f) {
			REX::INFO("aiming: sway {:.2f} degrees", drift);
		}
	}

	bool IsPlayers(const RE::AimModel& a_model)
	{
		return a_model.actor && a_model.actor == RE::PlayerCharacter::GetSingleton();
	}

	// The game's limit on recoil would hide the penalty in long bursts. Dividing what has built up before the shot and
	// multiplying it after scales the kick and the limit alike.
	struct AddRecoil
	{
		static void Hook(RE::AimModel* a_model)
		{
			const float scale = IsPlayers(*a_model) ? current.recoil.load() : 1.0f;
			if (scale == 1.0f || scale <= 0.0f) {
				original(a_model);
				return;
			}
			a_model->targetRecoilHead.x /= scale;
			a_model->targetRecoilHead.y /= scale;
			original(a_model);
			a_model->targetRecoilHead.x *= scale;
			a_model->targetRecoilHead.y *= scale;
		}

		static inline void (*original)(RE::AimModel*){ nullptr };
	};

	struct ConeOfFire
	{
		static void Hook(RE::AimModel* a_model, float* a_widest, float* a_narrowest)
		{
			original(a_model, a_widest, a_narrowest);
			if (IsPlayers(*a_model)) {
				const float scale = current.spread;
				*a_widest *= scale;
				*a_narrowest *= scale;
			}
		}

		static inline void (*original)(RE::AimModel*, float*, float*){ nullptr };
	};

	// Only the player's animation asks for this.
	struct ScopeSway
	{
		static float Hook(RE::Actor* a_player)
		{
			return original(a_player) * current.scopeSway;
		}

		static inline float (*original)(RE::Actor*){ nullptr };
	};

	struct Turn
	{
		static void Hook(RE::PlayerCharacter* a_player, float a_seconds, RE::NiPoint3& a_move, RE::NiPoint3& a_turn)
		{
			static Drift drift;
			const auto   turn = drift.Update(current.drift, a_seconds);
			a_turn.x += turn.pitch;
			a_turn.z += turn.yaw;
			original(a_player, a_seconds, a_move, a_turn);
		}

		static inline REL::Relocation<decltype(&Hook)> original;
	};

	// Each gun mod has its own animation for aiming. Some hold one pose, others move the gun by up to 2 degrees. This shows
	// the first pose of all of them, which is also the one that sights are lined up for. Can run on any thread.
	struct Pose
	{
		static void Hook(RE::hkbClipGenerator* a_clip, RE::hkbCharacter* const* a_context, void* a_children, void* a_output, float a_ahead)
		{
			if (!current.steadySights || !IsPlayersAimedIdle(*a_clip, a_context ? *a_context : nullptr)) {
				original(a_clip, a_context, a_children, a_output, a_ahead);
				return;
			}
			const float time = std::exchange(a_clip->m_localTime, a_clip->m_cropStartAmountLocalTime);
			original(a_clip, a_context, a_children, a_output, 0.0f);
			a_clip->m_localTime = time;
		}

		static bool IsPlayersAimedIdle(const RE::hkbClipGenerator& a_clip, const RE::hkbCharacter* a_character)
		{
			if (!Sights::IsAimedIdle(Text(a_clip.m_animationName)) || !a_character || !a_character->m_behaviorGraph) {
				return false;
			}
			const auto graph = Text(a_character->m_behaviorGraph->m_name);
			const bool players = Sights::IsFirstPerson(graph);

			// Says once that it works, and once which other bodies are left alone.
			static std::atomic_flag held;
			static std::atomic_flag left;
			if (!(players ? held : left).test_and_set()) {
				REX::INFO("sights: {} the aimed pose of {}", players ? "holding" : "not holding", graph);
			}
			return players;
		}

		static std::string_view Text(const RE::hkStringPtr& a_text)
		{
			const auto text = a_text.data();
			return text ? text : "";
		}

		static inline REL::Relocation<decltype(&Hook)> original;
	};

	// Runs on the main thread each frame the game isn't paused.
	struct PlayerUpdate
	{
		static void Hook(RE::PlayerCharacter* a_player, float a_delta)
		{
			original(a_player, a_delta);
			GameThread::Check("player update");

			using Clock = std::chrono::steady_clock;
			static Clock::time_point next;
			if (const auto now = Clock::now(); now >= next) {
				next = now + std::chrono::milliseconds(50);
				Refresh(*a_player);
			}
		}

		static inline REL::Relocation<decltype(&Hook)> original;
	};

	// A call in Fallout4.exe, by Address Library id and offset, and the function it must go to.
	struct Call
	{
		std::uint64_t  function;
		std::ptrdiff_t offset;
		std::uint64_t  target;

		std::uintptr_t Address() const { return REL::ID(function).address() + offset; }

		bool AsExpected() const
		{
			const auto   address = Address();
			std::int32_t distance = 0;
			std::memcpy(&distance, reinterpret_cast<const void*>(address + 1), sizeof(distance));
			if (*reinterpret_cast<const std::uint8_t*>(address) == 0xE8 && address + 5 + distance == REL::ID(target).address()) {
				return true;
			}
			REX::ERROR("the call at {:X} is not as expected; another plugin may have changed it", address);
			return false;
		}

		template <class H>
		void Install() const
		{
			H::original = reinterpret_cast<decltype(H::original)>(REL::ID(target).address());
			REL::GetTrampoline().write_call<5>(Address(), H::Hook);
		}
	};

	constexpr Call       RECOIL_CALL{ 1056037, 0x686, 369173 };  // TESObjectWEAP::Fire
	constexpr std::array CONE_CALLS{
		Call{ 251609, 0xAB, 1391756 },   // the directions of a shot's projectiles
		Call{ 300337, 0x23, 1391756 },   // the cone right now
		Call{ 1218510, 0xB6, 1391756 },  // the crosshair
	};
	constexpr Call SCOPE_SWAY_CALL{ 740864, 0x73, 211411 };  // PlayerCharacter::UpdateAnimation

	bool InstallHooks()
	{
		if (!RECOIL_CALL.AsExpected() || !std::ranges::all_of(CONE_CALLS, &Call::AsExpected) || !SCOPE_SWAY_CALL.AsExpected()) {
			REX::ERROR("nothing was changed; Strength doesn't matter for guns");
			return false;
		}
		RECOIL_CALL.Install<AddRecoil>();
		for (const auto& call : CONE_CALLS) {
			call.Install<ConeOfFire>();
		}
		SCOPE_SWAY_CALL.Install<ScopeSway>();

		REL::Relocation<std::uintptr_t> vtable{ RE::PlayerCharacter::VTABLE[0] };
		Turn::original = vtable.write_vfunc(0x125, Turn::Hook);
		PlayerUpdate::original = vtable.write_vfunc(0xCF, PlayerUpdate::Hook);

		REL::Relocation<std::uintptr_t> clips{ RE::hkbClipGenerator::VTABLE[0] };
		Pose::original = clips.write_vfunc(0x17, Pose::Hook);
		return true;
	}

	void LoadFamilies(RE::TESDataHandler& a_data)
	{
		std::ifstream file{ GunFamilies::FILE_PATH };
		if (!file) {
			REX::ERROR("{} is missing, so guns are sorted by their keywords only", GunFamilies::FILE_PATH);
			return;
		}
		for (auto& entry : GunFamilies::Read(file)) {
			if (const auto gun = a_data.LookupForm<RE::TESObjectWEAP>(entry.formID, entry.plugin)) {
				familyByGun.insert_or_assign(gun->GetFormID(), std::move(entry.family));
			}
		}
	}

	template <class T, class F>
	void ReadList(RE::TESDataHandler& a_data, RE::TESFormID a_id, F a_add)
	{
		const auto list = a_data.LookupForm<RE::BGSListForm>(a_id, PLUGIN_FILE);
		if (!list) {
			REX::ERROR("list {:03X} of {} is missing", a_id, PLUGIN_FILE);
			return;
		}
		for (const auto form : list->arrayOfForms) {
			if (const auto entry = form ? form->As<T>() : nullptr) {
				a_add(entry);
			} else {
				REX::WARN("an entry of list {:03X} is of the wrong kind", a_id);
			}
		}
	}

	// How the game's guns aim, whoever holds them. Changes the aim models in memory once, before any save loads; every gun
	// that is equipped later gets its own copy of them. Attachments still add to these numbers or multiply them.
	void AdjustAimModels(RE::TESDataHandler& a_data)
	{
		const bool  keepRecoil = Settings::Read("Aim", "bKeepRecoil", 1.0f, 1.0f) != 0.0f;
		const float aimedSpread = Settings::Read("Aim", "fAimedSpread", 10.0f, 100.0f) / 100.0f;
		const auto  ballistic = a_data.LookupForm<RE::BGSKeyword>(BALLISTIC_ID, GAME_FILE);
		const auto  shotgun = a_data.LookupForm<RE::BGSKeyword>(SHOTGUN_ID, GAME_FILE);

		std::unordered_set<const RE::BGSAimModel*> recoil;
		std::unordered_set<const RE::BGSAimModel*> spread;
		for (const auto gun : a_data.GetFormArray<RE::TESObjectWEAP>()) {
			const auto model = gun ? gun->weaponData.aimModel : nullptr;
			if (!model || gun->weaponData.flags.any(RE::WEAPON_FLAGS::kNotPlayable)) {
				continue;
			}
			if (keepRecoil) {
				model->aimModelData.aimModelRecoilDiminishSpringForce = 0.0f;
				recoil.insert(model);
			}
			// Shotguns keep their pattern, and heavy guns have no sights.
			if (Has(gun, ballistic) && !Has(gun, shotgun) && !Has(gun, heavyGun)) {
				model->aimModelData.aimModelConeIronSightsMultiplier = aimedSpread;
				spread.insert(model);
			}
		}
		REX::INFO("aim: recoil {} on {} aim models, spread while aiming x{:g} on {}", keepRecoil ? "stays until the player pulls back down" : "is left alone",
			recoil.size(), aimedSpread, spread.size());
	}

	// MCM opens from the pause menu and saves each change right away.
	class MenuSink : public RE::BSTEventSink<RE::MenuOpenCloseEvent>
	{
		RE::BSEventNotifyControl ProcessEvent(const RE::MenuOpenCloseEvent& a_event, RE::BSTEventSource<RE::MenuOpenCloseEvent>*) override
		{
			if (!a_event.opening && a_event.menuName == std::string_view{ "PauseMenu" }) {
				GameThread::AddTask("settings", [] { settings.Load(); });
			}
			return RE::BSEventNotifyControl::kContinue;
		}
	};

	void Start(RE::TESDataHandler& a_data)
	{
		heavyGun = a_data.LookupForm<RE::BGSKeyword>(HEAVY_GUN_ID, GAME_FILE);
		rifle = a_data.LookupForm<RE::BGSKeyword>(RIFLE_ID, GAME_FILE);
		LoadFamilies(a_data);
		ReadList<RE::TESAmmo>(a_data, HEAVY_AMMO_ID, [](const auto a_ammo) { heavyAmmo.insert(a_ammo); });
		ReadList<RE::TESAmmo>(a_data, MAGNUM_AMMO_ID, [](const auto a_ammo) { magnumAmmo.insert(a_ammo); });
		ReadList<RE::BGSPerk>(a_data, ALL_GUNS_PERKS_ID, [](const auto a_perk) { allGunsPerks.push_back(a_perk); });
		ReadList<RE::BGSPerk>(a_data, LONG_GUNS_PERKS_ID, [](const auto a_perk) { longGunsPerks.push_back(a_perk); });
		REX::INFO("{} guns sorted, {} heavy rounds, {} magnum rounds, {} perks", familyByGun.size(), heavyAmmo.size(), magnumAmmo.size(), allGunsPerks.size() + longGunsPerks.size());

		AdjustAimModels(a_data);
		settings.Load();
		if (!InstallHooks()) {
			settings.needed.clear();  // so that item cards don't show a requirement that does nothing
			return;
		}
		static MenuSink menuSink;
		if (const auto ui = RE::UI::GetSingleton()) {
			ui->RegisterSink(&menuSink);
		}
	}

	void OnMessage(F4SE::MessagingInterface::Message* a_message)
	{
		if (static bool started = false;
			a_message->type == F4SE::MessagingInterface::kGameDataReady && a_message->data && !std::exchange(started, true)) {
			if (const auto data = RE::TESDataHandler::GetSingleton()) {
				Start(*data);
			}
		}
	}
}

// See include/WeaponStrengthAPI.h.
extern "C" __declspec(dllexport) float WeaponStrength_Needed(const RE::TESForm* a_gun, const RE::TBO_InstanceData* a_instance)
{
	const auto gun = a_gun && a_gun->IsWeapon() ? static_cast<const RE::TESObjectWEAP*>(a_gun) : nullptr;
	return gun ? Needed(*gun, DataOf(*gun, a_instance), nullptr) : 0.0f;
}

// F4SE 0.6.23 loads a plugin only if it exports F4SEPlugin_Query as well as F4SEPlugin_Load.
F4SE_PLUGIN_QUERY(const F4SE::QueryInterface* a_f4se, F4SE::PluginInfo* a_info)
{
	a_info->infoVersion = F4SE::PluginInfo::kVersion;
	a_info->name = "WeaponStrength";
	a_info->version = 1;
	return !a_f4se->IsEditor() && a_f4se->RuntimeVersion() == F4SE::RUNTIME_1_10_163;
}

F4SE_PLUGIN_LOAD(const F4SE::LoadInterface* a_f4se)
{
	if (a_f4se->IsEditor() || a_f4se->RuntimeVersion() != F4SE::RUNTIME_1_10_163) {
		return false;
	}
	Startup::Init(a_f4se, { .trampoline = true, .trampolineSize = 128 });
	return F4SE::GetMessagingInterface()->RegisterListener(OnMessage);
}
