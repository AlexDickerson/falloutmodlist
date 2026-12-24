#include "Focus.h"
#include "GunFamilies.h"

#include <Startup.h>

extern "C" __declspec(dllimport) short __stdcall GetAsyncKeyState(int a_key);

namespace
{
	// MCM's own layout: shipped defaults, then what the player changed. Works without MCM.
	constexpr const char* DEFAULTS_FILE{ ".\\Data\\MCM\\Config\\BulletTime\\settings.ini" };
	constexpr const char* SETTINGS_FILE{ ".\\Data\\MCM\\Settings\\BulletTime.ini" };
	constexpr const char* OTHER{ "other" };

	// Windows virtual key codes, in the order of the dropdowns in MCM's config.json.
	constexpr std::array<std::int32_t, 19> KEYS{
		0, 'B', 'F', 'G', 'H', 'K', 'L', 'N', 'O', 'P', 'U', 'V', 'X', 'Y', 'Z',
		0x14, 0xA4, 0xA2, 0xA0  // Caps Lock, left Alt, left Ctrl, left Shift
	};
	constexpr std::array<std::int32_t, 4> MOUSE_BUTTONS{ 0, 0x05, 0x06, 0x04 };  // lower side, upper side, middle

	std::unordered_map<RE::TESFormID, std::string> familyByGun;

	struct Settings
	{
		std::array<std::int32_t, 2>             keys{};
		bool                                    toggle{ false };
		std::unordered_map<std::string, Speeds> families;  // only those with a slowdown

		static float ReadNumber(const char* a_section, const char* a_name, float a_default, float a_min, float a_max)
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
				if (result.ec == std::errc{} && result.ptr == end && number >= a_min && number <= a_max) {
					value = number;
				} else {
					REX::WARN("[{}] {} must be a number from {} to {}, so {} is used", a_section, a_name, a_min, a_max, value);
				}
			}
			return value;
		}

		// MCM stores the position in the dropdown.
		template <std::size_t N>
		static std::int32_t ReadKey(const char* a_name, const std::array<std::int32_t, N>& a_keys, std::size_t a_default)
		{
			const auto index = ReadNumber("Controls", a_name, static_cast<float>(a_default), 0.0f, static_cast<float>(N - 1));
			return a_keys[static_cast<std::size_t>(index)];
		}

		void Load(Focus& a_focus)
		{
			keys = { ReadKey("iKey", KEYS, 3), ReadKey("iMouseButton", MOUSE_BUTTONS, 1) };
			toggle = ReadNumber("Controls", "bToggle", 0.0f, 0.0f, 1.0f) != 0.0f;
			a_focus.minimumToStart = ReadNumber("General", "fMinActionPoints", 10.0f, 0.0f, 1000.0f);

			families.clear();
			for (const auto family : { "bolt", "semi", "assault", "smg", "shotgun", "lmg", "pistol", OTHER }) {
				Speeds speeds;
				speeds.world = ReadNumber(family, "fWorldSpeed", 100.0f, 5.0f, 100.0f) / 100.0f;
				speeds.player = ReadNumber(family, "fPlayerSpeed", 0.0f, 0.0f, 100.0f) / 100.0f;
				speeds.costPerSecond = ReadNumber(family, "fCostPerSecond", 15.0f, 0.0f, 1000.0f);
				if (speeds.player < 0.05f) {
					speeds.player = speeds.world;
				}
				if (speeds.world < 1.0f) {
					REX::INFO("{}: world {}, player {}, {} points per second", family, speeds.world, speeds.player, speeds.costPerSecond);
					families.emplace(family, speeds);
				}
			}
		}
	};

	// The slow time the game itself has, which Jet uses. It keeps one speed for the world and one for the
	// player, and slows sound to match. V.A.T.S. takes the world speed over for itself, so that is checked.
	class Slowdown
	{
	public:
		// Whether something else has slowed time, such as Jet or bleeding out.
		static bool IsForeign(const RE::VATS& a_vats)
		{
			return a_vats.magicTimeSlowdown > 0.0f || RE::BSTimer::QGlobalTimeMultiplierTarget() != 1.0f;
		}

		// False once something else has changed the speeds this set.
		bool IsIntact(const RE::VATS& a_vats) const
		{
			return a_vats.magicTimeSlowdown == applied->world && RE::BSTimer::QGlobalTimeMultiplierTarget() == applied->world;
		}

		bool IsApplied() const { return applied.has_value(); }

		void Apply(RE::VATS& a_vats, const Speeds& a_speeds)
		{
			if (applied != a_speeds) {
				a_vats.SetMagicTimeSlowdown(a_speeds.world, a_speeds.player);
				applied = a_speeds;
			}
		}

		// Undoes only what is still ours.
		void Remove(RE::VATS& a_vats)
		{
			if (!applied) {
				return;
			}
			if (IsIntact(a_vats)) {
				a_vats.SetMagicTimeSlowdown(0.0f, 1.0f);
			} else if (a_vats.magicTimeSlowdown == applied->world) {
				// V.A.T.S. runs the clock now. The call above would set it back to full speed.
				a_vats.magicTimeSlowdown = 0.0f;
				a_vats.playerMagicTimeSlowdown = 1.0f;
			}
			applied.reset();
		}

	private:
		std::optional<Speeds> applied;
	};

	// Saving can happen on another thread than the player's update.
	std::mutex mutex;
	Settings   settings;
	Focus      focus;
	Slowdown   slowdown;
	bool       suspended{ true };  // while a save is written or loaded

	// The gun in the player's hands. Thrown weapons sit in another equip index.
	RE::TESFormID EquippedGun(const RE::Actor& a_player)
	{
		static const REL::Relocation<const RE::BGSEquipIndex*> gunIndex{ REL::ID(1148511) };

		const auto process = a_player.currentProcess;
		if (!process || !process->middleHigh) {
			return 0;
		}
		const RE::BSAutoLock lock{ process->middleHigh->equippedItemsLock };
		for (const auto& equipped : process->middleHigh->equippedItems) {
			if (equipped.equipIndex.index == gunIndex->index && equipped.item.object && equipped.item.object->IsWeapon()) {
				return equipped.item.object->GetFormID();
			}
		}
		return 0;
	}

	const std::string& FamilyOf(RE::TESFormID a_gun)
	{
		static const std::string other{ OTHER };
		const auto               it = familyByGun.find(a_gun);
		return it != familyByGun.end() ? it->second : other;
	}

	// Asks Windows, so letting go of the key is noticed even if a menu was open at that moment.
	bool IsKeyDown()
	{
		return std::ranges::any_of(settings.keys, [](std::int32_t a_key) {
			return a_key > 0 && a_key < 0xFF && (GetAsyncKeyState(a_key) & 0x8000) != 0;
		});
	}

	bool IsWanted(bool a_aiming)
	{
		static bool wasDown = false;
		static bool on = false;

		const bool down = IsKeyDown();
		const bool pressed = down && !std::exchange(wasDown, down);
		if (!settings.toggle) {
			return down;
		}
		if (pressed) {
			// A press after the points ran out, or after lowering the gun, starts again.
			on = focus.IsActive() ? false : a_aiming;
			if (on) {
				focus.Reset();
			}
		} else if (!a_aiming && !focus.IsActive()) {
			on = false;
		}
		return on;
	}

	float RealSeconds()
	{
		using Clock = std::chrono::steady_clock;
		static Clock::time_point last{};

		const auto now = Clock::now();
		const auto seconds = std::chrono::duration<float>(now - std::exchange(last, now)).count();
		return std::clamp(seconds, 0.0f, 0.1f);  // a pause or a long hitch costs nothing
	}

	void Tick(RE::PlayerCharacter& a_player)
	{
		const std::scoped_lock lock{ mutex };

		const float seconds = RealSeconds();
		const auto  vats = RE::VATS::GetSingleton();
		const auto  ui = RE::UI::GetSingleton();
		const auto  values = RE::ActorValue::GetSingleton();
		if (suspended || !vats || !ui || !values || !values->actionPoints) {
			return;
		}

		if (slowdown.IsApplied() && !slowdown.IsIntact(*vats)) {
			REX::INFO("something else changed the speed of time, so the slowdown ends");
			slowdown.Remove(*vats);
			focus.Interrupt();
		}

		const bool aiming = a_player.gunState == RE::GUN_STATE::kSighted || a_player.gunState == RE::GUN_STATE::kFireSighted;

		Focus::Input in;
		in.wanted = IsWanted(aiming);
		in.aiming = aiming;
		in.seconds = seconds;
		if (in.wanted) {
			in.blocked = a_player.IsDead(false) || vats->mode.get() != RE::VATS::VATS_MODE_ENUM::kNone || ui->GetMenuOpen("VATSMenu") ||
			             (!slowdown.IsApplied() && Slowdown::IsForeign(*vats));
			if (const auto it = settings.families.find(FamilyOf(EquippedGun(a_player))); it != settings.families.end()) {
				in.gun = it->second;
			}
			in.actionPoints = a_player.GetActorValue(*values->actionPoints);
		}

		const bool wasActive = focus.IsActive();
		const auto out = focus.Update(in);
		if (out.speeds) {
			slowdown.Apply(*vats, *out.speeds);
		} else {
			slowdown.Remove(*vats);
		}
		if (out.cost > 0.0f) {
			// How the game charges for holding breath with a scope.
			a_player.ModActorValue(RE::ACTOR_VALUE_MODIFIER::kDamage, *values->actionPoints, -out.cost);
		}

		if (focus.IsActive() != wasActive) {
			const auto gun = EquippedGun(a_player);
			if (focus.IsActive()) {
				REX::INFO("start: gun {:08X}, {}, world {}, player {}, {:.0f} points", gun, FamilyOf(gun), out.speeds->world, out.speeds->player, in.actionPoints);
			} else {
				REX::INFO("end: {:.0f} points left", a_player.GetActorValue(*values->actionPoints));
			}
		}
	}

	// Runs on the main thread each frame the game isn't paused.
	struct PlayerUpdate
	{
		static void Hook(RE::PlayerCharacter* a_player, float a_delta)
		{
			original(a_player, a_delta);
			Tick(*a_player);
		}

		static inline REL::Relocation<decltype(&Hook)> original;
	};

	// The game writes a slowdown into the save, so it must be off while one is made.
	void Suspend()
	{
		const std::scoped_lock lock{ mutex };
		suspended = true;
		if (const auto vats = RE::VATS::GetSingleton()) {
			slowdown.Remove(*vats);
		}
		focus.Reset();
	}

	void Resume(bool a_readSettings)
	{
		const std::scoped_lock lock{ mutex };
		if (a_readSettings) {
			settings.Load(focus);
		}
		suspended = false;
	}

	// MCM opens from the pause menu and saves each change right away.
	class MenuSink : public RE::BSTEventSink<RE::MenuOpenCloseEvent>
	{
		RE::BSEventNotifyControl ProcessEvent(const RE::MenuOpenCloseEvent& a_event, RE::BSTEventSource<RE::MenuOpenCloseEvent>*) override
		{
			if (!a_event.opening && a_event.menuName == std::string_view{ "PauseMenu" }) {
				const std::scoped_lock lock{ mutex };
				settings.Load(focus);
			}
			return RE::BSEventNotifyControl::kContinue;
		}
	};

	void LoadFamilies()
	{
		std::ifstream file{ GunFamilies::FILE_PATH };
		if (!file) {
			REX::ERROR("{} is missing, so every gun counts as \"{}\"", GunFamilies::FILE_PATH, OTHER);
			return;
		}
		const auto  data = RE::TESDataHandler::GetSingleton();
		std::size_t missing = 0;
		for (auto& entry : GunFamilies::Read(file)) {
			const auto gun = data ? data->LookupForm<RE::TESObjectWEAP>(entry.formID, entry.plugin) : nullptr;
			if (gun) {
				familyByGun.insert_or_assign(gun->GetFormID(), std::move(entry.family));
			} else {
				++missing;
			}
		}
		REX::INFO("{} guns sorted into families, {} not in this game", familyByGun.size(), missing);
	}

	void OnMessage(F4SE::MessagingInterface::Message* a_message)
	{
		switch (a_message->type) {
		case F4SE::MessagingInterface::kGameDataReady:
			if (static bool started = false; a_message->data && !std::exchange(started, true)) {
				LoadFamilies();
				Resume(true);
				static MenuSink menuSink;
				if (const auto ui = RE::UI::GetSingleton()) {
					ui->RegisterSink(&menuSink);
				}
				REL::Relocation<std::uintptr_t> vtable{ RE::PlayerCharacter::VTABLE[0] };
				PlayerUpdate::original = vtable.write_vfunc(0xCF, PlayerUpdate::Hook);
			}
			break;
		case F4SE::MessagingInterface::kPreLoadGame:
		case F4SE::MessagingInterface::kPreSaveGame:
			Suspend();
			break;
		case F4SE::MessagingInterface::kPostSaveGame:
			Resume(false);
			break;
		case F4SE::MessagingInterface::kPostLoadGame:
		case F4SE::MessagingInterface::kNewGame:
			Resume(true);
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
	a_info->name = "BulletTime";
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
