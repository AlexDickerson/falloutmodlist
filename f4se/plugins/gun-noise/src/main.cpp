#include "Noise.h"

#include <GunNoiseAPI.h>
#include <Startup.h>

namespace
{
	constexpr std::string_view PLUGIN_FILE{ "GunNoise.esp" };
	constexpr RE::TESFormID    SUBSONIC_ID{ 0x800 };

	constexpr std::string_view GAME_FILE{ "Fallout4.esm" };
	constexpr RE::TESFormID    HAS_SILENCER_ID{ 0x1E05D6 };
	constexpr RE::TESFormID    SILENCED_SOUND_ID{ 0x054A67 };

	// MCM's own layout: shipped defaults, then what the player changed. Works without MCM.
	constexpr const char* DEFAULTS_FILE{ ".\\Data\\MCM\\Config\\GunNoise\\settings.ini" };
	constexpr const char* SETTINGS_FILE{ ".\\Data\\MCM\\Settings\\GunNoise.ini" };

	// Filled once, before any save loads, and only read after that.
	std::unordered_set<const RE::TESAmmo*> subsonic;
	std::array<const RE::BGSKeyword*, 2>   suppressorKeywords{};

	std::atomic<NoiseLevels> levels;
	std::atomic_bool         ready{ false };

	int ReadNoise(const char* a_name, int a_default)
	{
		constexpr float MAX{ 1000.0f };

		int value = a_default;
		for (const auto file : { DEFAULTS_FILE, SETTINGS_FILE }) {
			std::array<char, 32> text{};
			REX::W32::GetPrivateProfileStringA("Noise", a_name, "", text.data(), static_cast<std::uint32_t>(text.size()), file);
			const auto end = text.data() + std::strlen(text.data());
			if (end == text.data()) {
				continue;
			}
			float      number = 0.0f;
			const auto result = std::from_chars(text.data(), end, number);
			if (result.ec == std::errc{} && result.ptr == end && number >= 0.0f && number <= MAX) {
				value = static_cast<int>(number);
			} else {
				REX::WARN("{} must be a number from 0 to {}, so {} is used", a_name, MAX, value);
			}
		}
		return value;
	}

	void LoadSettings()
	{
		const NoiseLevels defaults;
		NoiseLevels       read;
		read.unsuppressed = ReadNoise("fUnsuppressed", defaults.unsuppressed);
		read.suppressed = ReadNoise("fSuppressed", defaults.suppressed);
		read.suppressedSubsonic = ReadNoise("fSuppressedSubsonic", defaults.suppressedSubsonic);
		levels = read;
		REX::INFO("noise: unsuppressed {}, suppressed {}, suppressed and subsonic {}", read.unsuppressed, read.suppressed, read.suppressedSubsonic);
	}

	bool IsSuppressed(const RE::BGSKeywordForm* a_keywords)
	{
		return a_keywords && a_keywords->keywords &&
		       std::ranges::any_of(std::span{ a_keywords->keywords, a_keywords->numKeywords }, [](const RE::BGSKeyword* a_keyword) {
			       return a_keyword && std::ranges::contains(suppressorKeywords, a_keyword);
		       });
	}

	using GunData = RE::TESObjectWEAP::InstanceData;

	const GunData& DataOf(const RE::TESObjectWEAP& a_gun, const RE::TBO_InstanceData* a_instance)
	{
		return a_instance ? *static_cast<const GunData*>(a_instance) : a_gun.weaponData;
	}

	Shot ShotOf(const RE::TESObjectWEAP& a_gun, const GunData& a_data, const RE::TESAmmo* a_ammo)
	{
		Shot shot;
		shot.suppressed = IsSuppressed(&a_gun) || IsSuppressed(a_data.keywords);
		shot.subsonic = subsonic.contains(a_ammo);
		shot.silentGun = a_data.soundLevel.get() == RE::SOUND_LEVEL::kSilent;
		return shot;
	}

	RE::TESAmmo* LoadedAmmo(const RE::Actor& a_actor)
	{
		// Thrown weapons sit in another equip index.
		static const REL::Relocation<const RE::BGSEquipIndex*> gunIndex{ REL::ID(1148511) };
		return a_actor.GetCurrentAmmo(*gunIndex);
	}

	// The noise a shot makes, or a_noise if this plugin has no say in it.
	int ShotNoise(const RE::Actor& a_actor, const RE::BGSObjectInstance& a_gun, int a_noise)
	{
		const auto weapon = a_gun.object ? a_gun.object->As<RE::TESObjectWEAP>() : nullptr;
		if (!weapon) {
			return a_noise;
		}
		const auto& data = DataOf(*weapon, a_gun.instanceData.get());
		if (data.type.get() != RE::WEAPON_TYPE::kGun) {
			return a_noise;
		}

		const auto loaded = LoadedAmmo(a_actor);
		const auto ammo = loaded ? loaded : data.ammo;
		const auto shot = ShotOf(*weapon, data, ammo);
		const int  noise = levels.load().For(shot).value_or(a_noise);

		// Only when something changed, so automatic fire doesn't flood the log.
		using Logged = std::tuple<RE::TESFormID, RE::TESFormID, int>;
		static std::mutex mutex;
		static Logged     last{};
		const Logged      now{ weapon->GetFormID(), ammo ? ammo->GetFormID() : 0, noise };
		const std::scoped_lock lock{ mutex };
		if (std::exchange(last, now) != now) {
			REX::INFO("gun {:08X}, round {:08X}: suppressed {}, subsonic {}, noise {} instead of {}",
				std::get<0>(now), std::get<1>(now), shot.suppressed, shot.subsonic, noise, a_noise);
		}
		return noise;
	}

	// TESObjectWEAP::Fire ends by telling the shooter how much noise they just made.
	struct SetNoise
	{
		static constexpr std::uint64_t  FIRE{ 1056037 };
		static constexpr std::ptrdiff_t CALL{ 0x888 };
		static constexpr std::uint64_t  TARGET{ 128771 };

		// mov rax, [r13+8], which reads the gun's instance data: proof that r13 is still the gun.
		static constexpr std::ptrdiff_t              READS_GUN{ 0x853 };
		static constexpr std::array<std::uint8_t, 4> READS_GUN_CODE{ 0x49, 0x8B, 0x45, 0x08 };

		static void Hook(RE::Actor* a_actor, int a_noise, const RE::BGSObjectInstance* a_gun)
		{
			if (ready && a_actor && a_gun && a_actor == RE::PlayerCharacter::GetSingleton()) {
				a_noise = ShotNoise(*a_actor, *a_gun, a_noise);
			}
			original(a_actor, a_noise);
		}

		static inline void (*original)(RE::Actor*, int){ nullptr };

		static bool Install()
		{
			const auto   fire = REL::ID(FIRE).address();
			const auto   call = fire + CALL;
			const auto   target = REL::ID(TARGET).address();
			std::int32_t distance = 0;
			std::memcpy(&distance, reinterpret_cast<const void*>(call + 1), sizeof(distance));
			if (*reinterpret_cast<const std::uint8_t*>(call) != 0xE8 || call + 5 + distance != target ||
				std::memcmp(reinterpret_cast<const void*>(fire + READS_GUN), READS_GUN_CODE.data(), READS_GUN_CODE.size()) != 0) {
				return false;
			}
			original = reinterpret_cast<decltype(original)>(target);

			// The call passes the actor and the noise. This adds the gun as the third argument:
			// mov r8, r13; jmp [rip+0]; and then the address of Hook.
			std::array<std::uint8_t, 17> code{ 0x4D, 0x8B, 0xC5, 0xFF, 0x25, 0, 0, 0, 0 };
			const auto                   hook = reinterpret_cast<std::uintptr_t>(&Hook);
			std::memcpy(code.data() + 9, &hook, sizeof(hook));

			auto&      trampoline = REL::GetTrampoline();
			const auto stub = trampoline.allocate(code.size());
			std::memcpy(stub, code.data(), code.size());
			trampoline.write_call<5>(call, reinterpret_cast<std::uintptr_t>(stub));
			return true;
		}
	};

	// MCM opens from the pause menu and saves each change right away.
	class MenuSink : public RE::BSTEventSink<RE::MenuOpenCloseEvent>
	{
		RE::BSEventNotifyControl ProcessEvent(const RE::MenuOpenCloseEvent& a_event, RE::BSTEventSource<RE::MenuOpenCloseEvent>*) override
		{
			if (!a_event.opening && a_event.menuName == std::string_view{ "PauseMenu" }) {
				LoadSettings();
			}
			return RE::BSEventNotifyControl::kContinue;
		}
	};

	void Start()
	{
		const auto data = RE::TESDataHandler::GetSingleton();
		if (!data) {
			return;
		}
		suppressorKeywords = {
			data->LookupForm<RE::BGSKeyword>(HAS_SILENCER_ID, GAME_FILE),
			data->LookupForm<RE::BGSKeyword>(SILENCED_SOUND_ID, GAME_FILE)
		};
		if (std::ranges::contains(suppressorKeywords, nullptr)) {
			REX::ERROR("a suppressor keyword of the base game is missing, so nothing was changed");
			return;
		}

		if (const auto list = data->LookupForm<RE::BGSListForm>(SUBSONIC_ID, PLUGIN_FILE)) {
			for (const auto form : list->arrayOfForms) {
				if (const auto ammo = form ? form->As<RE::TESAmmo>() : nullptr) {
					subsonic.insert(ammo);
				} else {
					REX::WARN("an entry of the subsonic list is not ammo");
				}
			}
		} else {
			REX::ERROR("{} is missing, so no round counts as subsonic", PLUGIN_FILE);
		}
		REX::INFO("{} subsonic rounds", subsonic.size());

		LoadSettings();
		static MenuSink menuSink;
		if (const auto ui = RE::UI::GetSingleton()) {
			ui->RegisterSink(&menuSink);
		}
		ready = true;
	}

	void OnMessage(F4SE::MessagingInterface::Message* a_message)
	{
		if (static bool started = false;
			a_message->type == F4SE::MessagingInterface::kGameDataReady && a_message->data && !std::exchange(started, true)) {
			Start();
		}
	}
}

// See include/GunNoiseAPI.h.
extern "C" __declspec(dllexport) int GunNoise_Shot(const RE::TESForm* a_gun, const RE::TBO_InstanceData* a_instance)
{
	const auto gun = ready && a_gun && a_gun->IsWeapon() ? static_cast<const RE::TESObjectWEAP*>(a_gun) : nullptr;
	if (!gun) {
		return -1;
	}
	const auto& data = DataOf(*gun, a_instance);
	if (data.type.get() != RE::WEAPON_TYPE::kGun) {
		return -1;
	}
	// The only guns this plugin leaves alone are silent ones, and the game gives those 10.
	constexpr float SILENT{ 10.0f };
	return levels.load().For(ShotOf(*gun, data, data.ammo)).value_or(static_cast<int>(SILENT * data.soundLevelMult));
}

// F4SE 0.6.23 loads a plugin only if it exports F4SEPlugin_Query as well as F4SEPlugin_Load.
F4SE_PLUGIN_QUERY(const F4SE::QueryInterface* a_f4se, F4SE::PluginInfo* a_info)
{
	a_info->infoVersion = F4SE::PluginInfo::kVersion;
	a_info->name = "GunNoise";
	a_info->version = 1;
	return !a_f4se->IsEditor() && a_f4se->RuntimeVersion() == F4SE::RUNTIME_1_10_163;
}

F4SE_PLUGIN_LOAD(const F4SE::LoadInterface* a_f4se)
{
	if (a_f4se->IsEditor() || a_f4se->RuntimeVersion() != F4SE::RUNTIME_1_10_163) {
		return false;
	}
	Startup::Init(a_f4se, { .trampoline = true, .trampolineSize = 64 });
	if (!SetNoise::Install()) {
		REX::ERROR("this Fallout4.exe is not laid out as expected, or another plugin changed it, so nothing was changed");
		return true;
	}

	// Returning false would unload the DLL while the game still calls its hook.
	F4SE::GetMessagingInterface()->RegisterListener(OnMessage);
	return true;
}
