#include "SavedChoices.h"
#include "Burst.h"
#include "FireModes.h"
#include "Rates.h"
#include "SoundList.h"

#include <AmmoCounter.h>
#include <GameThread.h>
#include <SelectFireAPI.h>
#include <Startup.h>

#include <fstream>

namespace
{
	constexpr std::string_view PLUGIN_FILE{ "SelectFire.esp" };
	constexpr RE::TESFormID    SELECT_FULL_AUTO_ID{ 0x802 };
	constexpr RE::TESFormID    SELECT_BURST_ID{ 0x803 };
	constexpr RE::TESFormID    BURST_ROUNDS_ID{ 0x810 };  // and the number of rounds, from 2 to 15
	constexpr RE::TESFormID    AUTO_SOUND_ID{ 0x0A191C };  // in Fallout4.esm, on every automatic receiver
	// The base game's sounds for guns that have none of their own for single shots.
	constexpr RE::TESFormID    SINGLE_SHOT_ID{ 0x0875BB };             // RifleCombatPlayer
	constexpr RE::TESFormID    SUPPRESSED_SINGLE_SHOT_ID{ 0x02B945 };  // Pistol10mmSilencedPlayer
	constexpr RE::TESFormID    SUPPRESSED_ID{ 0x054A67 };              // s_20_Silenced, a keyword on suppressors
	constexpr const char*      INI_FILE{ ".\\Data\\F4SE\\Plugins\\SelectFire.ini" };
	constexpr const char*      BURST_RATES_FILE{ "Data\\F4SE\\Plugins\\SelectFire_BurstRates.txt" };
	constexpr const char*      FAST_RATES_FILE{ "Data\\F4SE\\Plugins\\SelectFire_FastAutoRates.txt" };

	// Fire selector clicks that come with installed guns. The first one that is there is used.
	constexpr const char* DEFAULT_SWITCH_SOUND{ "HK_UMP.esp|809, AER15.esp|10, Zenit.esp|76" };

	// Keywords that a receiver adds to its gun to say which modes come on top of semi-auto.
	RE::BGSKeyword* selectFullAuto{ nullptr };
	RE::BGSKeyword* selectBurst{ nullptr };

	// For a burst of another length than 3. The place in the list is the number of rounds.
	std::array<RE::BGSKeyword*, 16> burstRounds{};

	RE::BGSKeyword* autoSound{ nullptr };
	std::int32_t    switchKey{ 0 };
	bool            showModes{ true };

	RE::BGSSoundDescriptorForm* switchSound{ nullptr };

	// True while a save loads. The choices in memory may still belong to the previous game.
	std::atomic_bool loading{ false };

	using FireModes::Mode;

	// The last mode picked for each type of gun, by form ID. A gun that was never switched has no entry.
	class Choices
	{
	public:
		void Set(RE::TESFormID a_weapon, Mode a_mode)
		{
			const std::scoped_lock lock{ mutex };
			modeByWeapon[a_weapon] = a_mode;
		}

		void Clear()
		{
			const std::scoped_lock lock{ mutex };
			modeByWeapon.clear();
		}

		std::optional<Mode> Get(RE::TESFormID a_weapon) const
		{
			const std::scoped_lock lock{ mutex };
			const auto             it = modeByWeapon.find(a_weapon);
			return it != modeByWeapon.end() ? std::optional{ it->second } : std::nullopt;
		}

		void Save(const F4SE::SerializationInterface* a_save) const
		{
			const std::scoped_lock lock{ mutex };
			if (modeByWeapon.size() > SavedChoices::LIMIT || !a_save->OpenRecord(RECORD, VERSION) || !a_save->WriteRecordData(static_cast<std::uint32_t>(modeByWeapon.size()))) {
				REX::ERROR("could not save the fire modes");
				return;
			}
			for (const auto& [weapon, mode] : modeByWeapon) {
				if (!a_save->WriteRecordData(weapon) || !a_save->WriteRecordData(ToSaved(mode))) {
					REX::ERROR("could not save the mode choices");
					return;
				}
			}
		}

		void Load(const F4SE::SerializationInterface* a_save)
		{
			const std::scoped_lock lock{ mutex };
			modeByWeapon.clear();

			std::uint32_t type = 0, version = 0, length = 0;
			while (a_save->GetNextRecordInfo(type, version, length)) {
				if (type != RECORD || version != VERSION) {
					continue;
				}
				if (!SavedChoices::Read(*a_save, length, modeByWeapon, FromSaved)) {
					REX::ERROR("discarded incomplete or invalid mode choices");
				}
			}
		}

	private:
		static constexpr std::uint32_t RECORD{ 'MODE' };
		static constexpr std::uint32_t VERSION{ 1 };

		// Saves from before burst fire have 0 and 1. An older DLL reads 2 and 3 as full auto.
		static std::uint8_t ToSaved(Mode a_mode) { return a_mode == Mode::kFastAuto ? 3 : a_mode == Mode::kBurst ? 2 : a_mode == Mode::kFullAuto ? 1 : 0; }
		static Mode         FromSaved(std::uint8_t a_mode) { return a_mode == 3 ? Mode::kFastAuto : a_mode == 2 ? Mode::kBurst : a_mode != 0 ? Mode::kFullAuto : Mode::kSemiAuto; }

		mutable std::mutex                      mutex;
		std::unordered_map<RE::TESFormID, Mode> modeByWeapon;
	};
	Choices choices;

	// The data of this one gun, built from its parts. Null for a gun without any, which has only the
	// record that all its copies share, so it is left alone.
	RE::TESObjectWEAP::InstanceData* GunData(const RE::EquippedItem& a_gun)
	{
		return static_cast<RE::TESObjectWEAP::InstanceData*>(a_gun.item.instanceData.get());
	}

	bool IsAuto(const RE::TESObjectWEAP::InstanceData& a_data)
	{
		return a_data.flags.all(RE::WEAPON_FLAGS::kAutomatic);
	}

	// The game reads the flag on each trigger pull to choose between its single and automatic fire
	// actions. The keyword is the one automatic receivers add for the looping fire sound. The gun's
	// data owns its keyword list, so no other gun is affected.
	void SetAuto(RE::TESObjectWEAP::InstanceData& a_data, bool a_auto)
	{
		if (a_auto) {
			a_data.flags.set(RE::WEAPON_FLAGS::kAutomatic);
		} else {
			a_data.flags.reset(RE::WEAPON_FLAGS::kAutomatic);
		}

		if (a_data.keywords && autoSound && a_data.keywords->GetKeywordIndex(autoSound).has_value() != a_auto) {
			if (a_auto) {
				a_data.keywords->AddKeyword(autoSound);
			} else {
				a_data.keywords->RemoveKeyword(autoSound);
			}
		}
	}

	bool IsLoop(const RE::BGSSoundDescriptorForm* a_sound)
	{
		// Asks the sound itself, as the game does before each shot. Checked against the 1.10.163 disassembly.
		using func_t = bool(const RE::BGSSoundDescriptorForm*);
		static const REL::Relocation<func_t*> func{ REL::ID(13527) };
		return a_sound && func(a_sound);
	}

	// The game picks a gun's fire sound by its keywords when it is equipped, and keeps it. Without a new
	// pick after the mode changes, a single shot starts the automatic loop and nothing ends it.
	void UpdateSound(RE::Actor& a_player, RE::EquippedItem& a_gun)
	{
		const auto equipped = static_cast<RE::EquippedWeaponData*>(a_gun.data.get());
		const auto data = GunData(a_gun);
		if (!equipped || !data) {
			return;
		}
		equipped->SetupFireSounds(a_player, static_cast<RE::BGSObjectInstanceT<RE::TESObjectWEAP>&>(a_gun.item));

		// Some guns were made for automatic fire only: no single shot sound, or the loop for every mode.
		const auto picked = equipped->attackSoundData;
		if (IsAuto(*data) || (picked && !IsLoop(picked->descriptor))) {
			return;
		}
		const auto suppressor = RE::TESForm::GetFormByID<RE::BGSKeyword>(SUPPRESSED_ID);
		const bool suppressed = suppressor && data->keywords && data->keywords->GetKeywordIndex(suppressor).has_value();
		const auto sound = RE::TESForm::GetFormByID<RE::BGSSoundKeywordMapping>(suppressed ? SUPPRESSED_SINGLE_SHOT_ID : SINGLE_SHOT_ID);
		if (sound) {
			equipped->attackSoundData = sound;
			REX::INFO("weapon {:08X} has no single shot sound, so it uses {:08X}", a_gun.item.object->GetFormID(), sound->GetFormID());
		}
	}

	// The gun in the player's hands. Thrown weapons sit in another equip index.
	std::optional<RE::EquippedItem> EquippedGun(const RE::Actor& a_player)
	{
		static const REL::Relocation<const RE::BGSEquipIndex*> gunIndex{ REL::ID(1148511) };

		const auto process = a_player.currentProcess;
		if (!process || !process->middleHigh) {
			return std::nullopt;
		}
		const RE::BSAutoLock lock{ process->middleHigh->equippedItemsLock };
		for (const auto& equipped : process->middleHigh->equippedItems) {
			if (equipped.equipIndex.index == gunIndex->index && equipped.item.object && equipped.item.object->IsWeapon()) {
				return equipped;
			}
		}
		return std::nullopt;
	}

	bool HasKeyword(const RE::TESObjectWEAP::InstanceData& a_data, RE::BGSKeyword* a_keyword)
	{
		return a_data.keywords && a_keyword && a_data.keywords->GetKeywordIndex(a_keyword).has_value();
	}

	int BurstRounds(const RE::TESObjectWEAP::InstanceData& a_data)
	{
		for (std::size_t rounds = 0; rounds < burstRounds.size(); ++rounds) {
			if (HasKeyword(a_data, burstRounds[rounds])) {
				return static_cast<int>(rounds);
			}
		}
		return Burst::DEFAULT_ROUNDS;
	}

	// Guns with their own speed in burst, and guns with a second, faster full auto, by form ID. The number is how many
	// times as fast as the gun's own speed. Filled once, before any save loads.
	std::unordered_map<RE::TESFormID, float> burstFactors;
	std::unordered_map<RE::TESFormID, float> fastFactors;
	Rates::Speeds                            speeds;

	// The modes of the gun in hand and the one it is in. Burst is automatic fire to the game, so only the
	// remembered mode tells the two apart.
	FireModes::Selector SelectorOf(RE::TESFormID a_weapon, const RE::TESObjectWEAP::InstanceData* data)
	{
		if (!data) {
			return {};
		}
		FireModes::Selector selector;
		selector.fullAuto = HasKeyword(*data, selectFullAuto);
		selector.burst = HasKeyword(*data, selectBurst);
		if (!selector.fullAuto && !selector.burst) {
			// A gun listed for a fast full auto needs no keyword to have just that and its slow one, as long as
			// its receiver makes it automatic.
			if (!IsAuto(*data) || !fastFactors.contains(a_weapon)) {
				return {};
			}
			selector.fullAuto = true;
			selector.semi = false;
		}
		if (selector.burst) {
			selector.rounds = BurstRounds(*data);
		}
		// The ammo counter has no room for a burst and two full autos, and no gun has all of them.
		selector.twoSpeeds = selector.fullAuto && !selector.burst && fastFactors.contains(a_weapon);

		if (!IsAuto(*data)) {
			selector.mode = Mode::kSemiAuto;
		} else if (selector.burst && (!selector.fullAuto || choices.Get(a_weapon) == Mode::kBurst)) {
			selector.mode = Mode::kBurst;
		} else if (selector.twoSpeeds && choices.Get(a_weapon) == Mode::kFastAuto) {
			selector.mode = Mode::kFastAuto;
		} else {
			selector.mode = Mode::kFullAuto;
		}
		return selector;
	}

	FireModes::Selector SelectorOf(const RE::EquippedItem& a_gun)
	{
		return SelectorOf(a_gun.item.object->GetFormID(), GunData(a_gun));
	}

	// The game asks the gun's data for its speed while it runs, so a new value takes effect at once. It sets how
	// fast the firing animation plays, and with that the rounds a minute.
	void SetSpeed(const RE::EquippedItem& a_gun, Mode a_mode)
	{
		const auto data = GunData(a_gun);
		const auto weapon = a_gun.item.object->GetFormID();
		const auto burst = burstFactors.find(weapon);
		const auto fast = fastFactors.find(weapon);
		if (!data || (burst == burstFactors.end() && fast == fastFactors.end())) {
			return;
		}
		float factor = 1.0f;
		if (a_mode == Mode::kBurst && burst != burstFactors.end()) {
			factor = burst->second;
		} else if (a_mode == Mode::kFastAuto && fast != fastFactors.end()) {
			factor = fast->second;
		}
		const float speed = speeds.Apply(data, data->speed, factor);
		if (speed != data->speed) {
			REX::INFO("weapon {:08X} speed {:.2f} is now {:.2f}", a_gun.item.object->GetFormID(), data->speed, speed);
			data->speed = speed;
		}
	}

	// The click when the mode changes.
	namespace SwitchSound
	{
		// The last click, until the log has its length. The game knows that only once the file is loaded, some frames
		// after it was asked to play.
		struct Started
		{
			RE::BSSoundHandle                     handle;
			std::chrono::steady_clock::time_point since;
		};
		std::mutex             mutex;
		std::optional<Started> started;

		// Plays it as the game plays its menu sounds (checked against the 1.10.163 disassembly), but keeps the sound's
		// own output, which for these is the player's gun.
		void Play()
		{
			constexpr std::uint32_t USAGE_FLAGS{ 0x12 };

			const auto audio = RE::BSAudioManager::GetSingleton();
			if (!switchSound || !audio) {
				return;
			}
			RE::BSSoundHandle handle;
			if (audio->GetSoundHandle(handle, switchSound, 0.0f, USAGE_FLAGS) && handle.Play()) {
				REX::INFO("played switch sound {:08X}", switchSound->GetFormID());
				const std::scoped_lock lock{ mutex };
				started = { handle, std::chrono::steady_clock::now() };
			} else {
				REX::WARN("could not play switch sound {:08X}", switchSound->GetFormID());
			}
		}

		bool Waiting()
		{
			const std::scoped_lock lock{ mutex };
			return started.has_value();
		}

		// Every frame until the length is known. A length of 0 after a second means that the game never loaded the file.
		void LogLength()
		{
			using namespace std::chrono_literals;
			const std::scoped_lock lock{ mutex };
			if (!started) {
				return;
			}
			const auto length = started->handle.GetDuration();
			if (length != 0 || std::chrono::steady_clock::now() - started->since > 1s) {
				REX::INFO("switch sound length {}", length);
				started.reset();
			}
		}
	}

	// Passes the fire mode of the gun in hand to the HUD, which draws it on its own thread, and to the trigger.
	namespace Hud
	{
		std::mutex          mutex;
		FireModes::Selector selector;

		FireModes::Selector Current()
		{
			const std::scoped_lock lock{ mutex };
			return selector;
		}

		// On the main thread, where the player's gun can be read.
		void UpdateMode()
		{
			const auto             player = RE::PlayerCharacter::GetSingleton();
			const auto             gun = player && !loading ? EquippedGun(*player) : std::nullopt;
			const auto             now = gun ? SelectorOf(*gun) : FireModes::Selector{};
			if (gun) {
				SetSpeed(*gun, now.mode);
			}
			const std::scoped_lock lock{ mutex };
			selector = now;
		}

		// Runs each time the HUD updates, on the thread that may touch it.
		struct AdvanceMovie
		{
			static void Hook(RE::HUDMenu* a_menu, float a_seconds, std::uint64_t a_time)
			{
				original(a_menu, a_seconds, a_time);
				GameThread::Check("HUD update");

				// Switching and equipping update the mode at once. This catches every other change.
				constexpr float CHECK_SECONDS{ 0.5f };
				static float    age{ 0.0f };
				if (age += a_seconds; age >= CHECK_SECONDS) {
					age = 0.0f;
					GameThread::AddTask("mode update", UpdateMode);
				}
				if (SwitchSound::Waiting()) {
					GameThread::AddTask("switch sound length", SwitchSound::LogLength);
				}
				if (!showModes) {
					return;
				}

				static const AmmoCounter::Drawing                drawing{ "ironManFireModes", "ClipCount_tf" };
				static AmmoCounter::Refresh<FireModes::Selector> refresh;

				const auto wanted = Current();
				refresh.Update(*a_menu, a_seconds, wanted, [&](bool a_redraw) {
					return drawing.Show(*a_menu, FireModes::Draw(wanted), a_redraw);
				});
			}

			static inline REL::Relocation<decltype(&Hook)> original;
		};
	}

	// Plays the player's finger on the trigger in burst mode. The gun fires as in full auto, and the game is
	// told that the trigger is up after the last shot instead of when the button is.
	namespace Trigger
	{
		std::mutex         mutex;
		Burst::Trigger     burst;
		Burst::SinglePulls single;
		bool               gamepad{ false };  // the last pull came from one

		void Reset()
		{
			const std::scoped_lock lock{ mutex };
			burst.Reset();
		}

		bool IsFiring()
		{
			const std::scoped_lock lock{ mutex };
			return burst.Firing();
		}

		// The player's last event for the trigger, to be sent again as a release. The game's events don't
		// outlive the call. Their name does: it is in the control map.
		class LastEvent
		{
		public:
			void Set(const RE::ButtonEvent& a_event)
			{
				std::memcpy(bytes.data(), &a_event, bytes.size());
				known = true;
			}

			RE::ButtonEvent* AsRelease()
			{
				if (!known) {
					return nullptr;
				}
				const auto event = reinterpret_cast<RE::ButtonEvent*>(bytes.data());
				event->next = nullptr;
				event->handled = RE::InputEvent::HANDLED_RESULT::kUnhandled;
				event->value = 0.0f;
				event->heldDownSecs = std::max(event->heldDownSecs, 0.01f);
				return event;
			}

		private:
			alignas(RE::ButtonEvent) std::array<std::byte, sizeof(RE::ButtonEvent)> bytes{};
			bool known{ false };
		};
		LastEvent lastEvent;  // only touched where the game handles input

		// AttackBlockHandler::OnButtonEvent. In automatic mode it asks for the next shot as long as the button
		// is held, and ends the firing animation when it is let go.
		struct OnButton
		{
			static void Hook(RE::AttackBlockHandler* a_handler, RE::ButtonEvent* a_event)
			{
				if (a_event->strUserEvent == "ForceRelease") {
					Reset();
				} else if (a_event->strUserEvent == "PrimaryAttack") {
					lastEvent.Set(*a_event);
					if (!Passes(*a_event)) {
						a_event->handled = RE::InputEvent::HANDLED_RESULT::kStop;
						return;
					}
				}
				original(a_handler, a_event);
			}

			static bool Passes(const RE::ButtonEvent& a_event)
			{
				const auto             selector = Hud::Current();
				const std::scoped_lock lock{ mutex };
				if (a_event.value == 0.0f) {
					return burst.Release();
				}
				if (a_event.heldDownSecs != 0.0f) {
					return burst.Hold();
				}
				single.Press(RE::AITimer::fTimer());
				gamepad = a_event.device == RE::INPUT_DEVICE::kGamepad;
				if (selector.mode != Mode::kBurst) {
					burst.Reset();
					return true;
				}
				return burst.Press(RE::AITimer::fTimer(), selector.rounds);
			}

			static inline void (*original)(RE::AttackBlockHandler*, RE::ButtonEvent*){ nullptr };
		};

		// AttackBlockHandler::PerFrameUpdate, which starts the shots that were asked for.
		struct EveryFrame
		{
			static void Hook(RE::AttackBlockHandler* a_handler)
			{
				if (IsOver()) {
					if (const auto release = lastEvent.AsRelease()) {
						OnButton::original(a_handler, release);
					}
				}
				original(a_handler);
			}

			static bool IsOver()
			{
				const auto             player = RE::PlayerCharacter::GetSingleton();
				const bool             reloading = player && player->gunState == RE::GUN_STATE::kReloading;
				const std::scoped_lock lock{ mutex };
				return burst.Update(RE::AITimer::fTimer(), reloading);
			}

			static inline void (*original)(RE::AttackBlockHandler*){ nullptr };
		};

		// The handler of the "weaponFire" animation event, which fires the gun.
		struct WeaponFire
		{
			static bool Hook(void* a_handler, RE::Actor* a_actor, const RE::BSFixedString* a_side)
			{
				if (a_actor && a_actor == RE::PlayerCharacter::GetSingleton() && a_side) {
					// Throwing a grenade or a mine is a "shot" as well, but not the gun's.
					if (const auto index = EquipIndex(*a_actor, *a_side); index != GunIndex()) {
						REX::INFO("left alone a shot that isn't the gun's, equip index {}", static_cast<std::int32_t>(index));
					} else if (!Allowed(*a_actor)) {
						return true;
					}
				}
				return original(a_handler, a_actor, a_side);
			}

			static std::uint32_t GunIndex()
			{
				static const REL::Relocation<const std::uint32_t*> index{ REL::ID(1148511) };
				return *index;
			}

			// What the event fires, worked out as the game's handler does it: the number that comes with the event,
			// or the game's own choice if there is none.
			static std::uint32_t EquipIndex(const RE::Actor& a_player, const RE::BSFixedString& a_side)
			{
				if (!a_side.empty()) {
					return static_cast<std::uint32_t>(std::atoi(a_side.c_str()));
				}
				using func_t = std::uint32_t*(const RE::Actor*, std::uint32_t*, const RE::BGSObjectInstance*);
				static const REL::Relocation<func_t*> func{ REL::ID(652104) };
				const RE::BGSObjectInstance           any{ nullptr, nullptr };
				std::uint32_t                         index{ 0 };
				return *func(&a_player, &index, &any);
			}

			static bool Allowed(const RE::Actor& a_player)
			{
				// VATS fires by itself.
				if (const auto ui = RE::UI::GetSingleton(); ui && ui->GetMenuOpen("VATSMenu")) {
					return true;
				}
				const bool             oneEach = OneRoundEach(a_player);
				const auto             now = RE::AITimer::fTimer();
				const std::scoped_lock lock{ mutex };
				const bool             pulled = single.Shot();
				if (oneEach && !gamepad && !pulled) {
					REX::INFO("held back a second round in semi-auto, {:.3f} s after the pull, attack state {:X}, gun state {}",
						now - single.LastPull(), AttackState(a_player), std::to_underlying(a_player.gunState));
					return false;
				}
				return burst.Shot(now);
			}

			// In semi-auto. Not for a gun that goes on firing while the trigger is held even then, and not for a
			// gamepad, where the game also takes half a release for a new pull.
			static bool OneRoundEach(const RE::Actor& a_player)
			{
				if (Hud::Current().mode != Mode::kSemiAuto) {
					return false;
				}
				const auto gun = EquippedGun(a_player);
				const auto data = gun ? GunData(*gun) : nullptr;
				return data && !IsAuto(*data) && !data->flags.all(RE::WEAPON_FLAGS::kRepeatableSingleFire);
			}

			// F is a shot that was asked for, 10 and 11 one that was fired, automatic or not.
			static std::uint32_t AttackState(const RE::Actor& a_player)
			{
				using func_t = std::uint32_t(const RE::Actor*, std::uint32_t);
				static const REL::Relocation<func_t*> func{ REL::ID(794373) };
				return func(&a_player, GunIndex());
			}

			static inline bool (*original)(void*, RE::Actor*, const RE::BSFixedString*){ nullptr };
		};

		// Checked against the 1.10.163 disassembly. Another plugin may have replaced a function already, so
		// what is in the table is kept and called.
		void Install()
		{
			const auto replace = []<class H>(H, REL::ID a_vtable, std::size_t a_slot) {
				REL::Relocation<std::uintptr_t> table{ a_vtable };
				H::original = reinterpret_cast<decltype(H::original)>(table.write_vfunc(a_slot, reinterpret_cast<std::uintptr_t>(&H::Hook)));
			};
			replace(WeaponFire{}, REL::ID(1548757), 1);
			replace(OnButton{}, REL::ID(1001789), 8);
			replace(EveryFrame{}, REL::ID(1001789), 9);
		}
	}

	// Puts the remembered mode back on the gun in hand.
	void ApplyChoice()
	{
		const auto player = RE::PlayerCharacter::GetSingleton();
		auto       gun = player && !loading ? EquippedGun(*player) : std::nullopt;
		if (!gun) {
			return;
		}
		const auto data = GunData(*gun);
		const auto choice = choices.Get(gun->item.object->GetFormID());
		const auto selector = gun ? SelectorOf(*gun) : FireModes::Selector{};
		if (data && choice && selector.mode != Mode::kFixed) {
			// A save can hold semi-auto for a gun that had it then and hasn't now.
			SetAuto(*data, *choice != Mode::kSemiAuto || !selector.semi);
			UpdateSound(*player, *gun);
		}
		Hud::UpdateMode();
	}

	// Not while firing: the game would end an automatic burst as if it were a single shot.
	bool CanSwitchNow(const RE::Actor& a_player)
	{
		const auto ui = RE::UI::GetSingleton();
		if (loading || !ui || ui->GameIsPaused() || ui->GetMenuOpen("VATSMenu") || !a_player.GetWeaponMagicDrawn() || Trigger::IsFiring()) {
			return false;
		}
		// The game holds the gun at the ready for about five seconds after some shots. That is state 5, which
		// CommonLibF4 calls kThrowing by mistake: ReadyStateChangeHandler sets it. So it doesn't count here.
		switch (a_player.gunState) {
		case RE::GUN_STATE::kReloading:
		case RE::GUN_STATE::kFire:
		case RE::GUN_STATE::kFireSighted:
			return false;
		default:
			return true;
		}
	}

	void SwitchMode()
	{
		const auto player = RE::PlayerCharacter::GetSingleton();
		if (!player || !CanSwitchNow(*player)) {
			return;
		}
		auto gun = EquippedGun(*player);
		if (!gun) {
			return;
		}
		const auto weapon = gun->item.object->GetFormID();
		const auto selector = SelectorOf(*gun);
		if (selector.mode == Mode::kFixed) {
			RE::SendHUDMessage::ShowHUDMessage("This gun has one fire mode", nullptr, false, false);
			REX::INFO("weapon {:08X} has no select fire receiver", weapon);
			return;
		}

		const auto newMode = FireModes::Next(selector);
		SetAuto(*GunData(*gun), newMode != Mode::kSemiAuto);
		UpdateSound(*player, *gun);
		choices.Set(weapon, newMode);
		SwitchSound::Play();
		Hud::UpdateMode();

		// The selector on the ammo counter already shows it.
		std::string name{ "Semi-auto" };
		if (newMode == Mode::kBurst) {
			name = std::format("{}-round burst", selector.rounds);
		} else if (newMode == Mode::kFastAuto) {
			name = "Fast full auto";
		} else if (newMode == Mode::kFullAuto) {
			name = selector.twoSpeeds ? "Slow full auto" : "Full auto";
		}
		if (!showModes) {
			RE::SendHUDMessage::ShowHUDMessage(name.c_str(), nullptr, false, false);
		}
		REX::INFO("weapon {:08X} is now in {}", weapon, name);
	}

	class KeyHandler : public RE::BSInputEventUser
	{
		// Only listens. Answering false leaves the key to everything else that uses it.
		bool ShouldHandleEvent(const RE::InputEvent* a_event) override
		{
			const auto button = a_event ? a_event->As<RE::ButtonEvent>() : nullptr;
			if (button && button->device == RE::INPUT_DEVICE::kKeyboard && button->idCode == switchKey && button->QJustPressed()) {
				GameThread::AddTask("fire mode key", SwitchMode);
			}
			return false;
		}
	};

	// Equipping a gun, or changing its parts at a workbench, can bring freshly built gun data with the
	// receiver's own mode. This puts the remembered mode back once the game is done, because it may hold
	// locks here that reading the gun's parts needs. AmmoSwitch hooks the same call, so the original
	// target must be kept and called.
	struct EquipGun
	{
		static void Hook(RE::AIProcess* a_process, RE::Actor* a_actor, const RE::EquippedItem& a_item)
		{
			original(a_process, a_actor, a_item);
			if (!loading && a_actor && a_actor == RE::PlayerCharacter::GetSingleton() && a_item.item.object && a_item.item.object->IsWeapon()) {
				GameThread::AddTask("after equipping", ApplyChoice);
			}
		}

		static inline void (*original)(RE::AIProcess*, RE::Actor*, const RE::EquippedItem&){ nullptr };
	};

	template <class F>
	bool HookCall(REL::ID a_function, std::ptrdiff_t a_offset, F* a_hook, F*& a_original)
	{
		const auto call = a_function.address() + a_offset;
		if (*reinterpret_cast<const std::uint8_t*>(call) != 0xE8) {
			REX::ERROR("no call at {:X}", call);
			return false;
		}
		a_original = reinterpret_cast<F*>(REL::GetTrampoline().write_call<5>(call, a_hook));
		return true;
	}

	void LoadRates(const char* a_path, std::unordered_map<RE::TESFormID, float>& a_factors, std::string_view a_what)
	{
		std::ifstream file{ a_path };
		if (!file) {
			REX::WARN("{} is missing, so no gun has {}", a_path, a_what);
			return;
		}
		const auto  data = RE::TESDataHandler::GetSingleton();
		std::size_t missing = 0;
		for (std::string text; std::getline(file, text);) {
			const auto line = Rates::Parse(text);
			if (!line) {
				if (!text.empty() && !text.starts_with('#') && text != "\r") {
					REX::WARN("this line of {} can't be read: {}", a_path, text);
				}
				continue;
			}
			const auto gun = data ? data->LookupForm<RE::TESObjectWEAP>(line->record, line->plugin) : nullptr;
			if (gun) {
				a_factors.insert_or_assign(gun->GetFormID(), line->factor);
			} else {
				++missing;
			}
		}
		REX::INFO("{} guns have {}, {} listed are not in this game", a_factors.size(), a_what, missing);
	}

	void LoadSwitchSound(RE::TESDataHandler& a_data)
	{
		std::array<char, 512> text{};
		REX::W32::GetPrivateProfileStringA("Sound", "sSwitchSound", DEFAULT_SWITCH_SOUND, text.data(), static_cast<std::uint32_t>(text.size()), INI_FILE);
		if (text[0] == '\0') {
			REX::INFO("the switch sound is turned off");
			return;
		}
		for (const auto& sound : SoundList::Parse(text.data())) {
			switchSound = a_data.LookupForm<RE::BGSSoundDescriptorForm>(sound.record, sound.plugin);
			if (switchSound) {
				REX::INFO("switch sound {:06X} from {}", sound.record, sound.plugin);
				return;
			}
		}
		REX::WARN("none of the switch sounds are in this game: {}", text.data());
	}

	void Start()
	{
		static KeyHandler handler;

		const auto data = RE::TESDataHandler::GetSingleton();
		if (!data) {
			return;
		}
		selectFullAuto = data->LookupForm<RE::BGSKeyword>(SELECT_FULL_AUTO_ID, PLUGIN_FILE);
		selectBurst = data->LookupForm<RE::BGSKeyword>(SELECT_BURST_ID, PLUGIN_FILE);
		if (!selectFullAuto || !selectBurst) {
			REX::ERROR("the receiver keywords are missing from {}, so no gun can switch fire mode", PLUGIN_FILE);
			return;
		}
		for (std::uint32_t rounds = 2; rounds < burstRounds.size(); ++rounds) {
			burstRounds[rounds] = data->LookupForm<RE::BGSKeyword>(BURST_ROUNDS_ID + rounds, PLUGIN_FILE);
		}
		autoSound = RE::TESForm::GetFormByID<RE::BGSKeyword>(AUTO_SOUND_ID);
		if (!autoSound) {
			REX::WARN("keyword {:08X} not found, so fire sounds may not match the mode", AUTO_SOUND_ID);
		}
		LoadRates(BURST_RATES_FILE, burstFactors, "their own burst speed");
		LoadRates(FAST_RATES_FILE, fastFactors, "a fast full auto");
		switchKey = static_cast<std::int32_t>(REX::W32::GetPrivateProfileIntA("Controls", "iSwitchKey", 78, INI_FILE));
		showModes = REX::W32::GetPrivateProfileIntA("Display", "bShowModes", 1, INI_FILE) != 0;
		LoadSwitchSound(*data);
		if (const auto controls = RE::MenuControls::GetSingleton(); controls && switchKey != 0) {
			controls->RegisterHandler(&handler);
		}
		REX::INFO("ready, key {}", switchKey);
	}

	void OnMessage(F4SE::MessagingInterface::Message* a_message)
	{
		switch (a_message->type) {
		case F4SE::MessagingInterface::kGameDataReady:
			if (static bool started = false; a_message->data && !std::exchange(started, true)) {
				Start();
			}
			break;
		case F4SE::MessagingInterface::kPreLoadGame:
			loading = true;
			Trigger::Reset();
			break;
		case F4SE::MessagingInterface::kPostLoadGame:
			loading = false;
			GameThread::AddTask("after loading", ApplyChoice);
			break;
		default:
			break;
		}
	}
}

// See include/SelectFireAPI.h.
namespace
{
	// A gun that isn't in hand still has its receiver's own mode. The remembered one is put on when it is drawn.
	FireModes::Selector CarriedSelector(const RE::TESObjectWEAP& a_weapon, const RE::TESObjectWEAP::InstanceData* a_data)
	{
		auto       selector = SelectorOf(a_weapon.GetFormID(), a_data);
		const auto choice = choices.Get(a_weapon.GetFormID());
		if (selector.mode != Mode::kFixed && choice && FireModes::Has(selector, *choice)) {
			selector.mode = *choice;
		}
		return selector;
	}

	bool InHand(const RE::TESObjectWEAP::InstanceData* a_data)
	{
		const auto player = RE::PlayerCharacter::GetSingleton();
		const auto gun = player ? EquippedGun(*player) : std::nullopt;
		return gun && a_data && GunData(*gun) == a_data;
	}
}

extern "C" __declspec(dllexport) bool SelectFire_Read(const void* a_weapon, const void* a_data, SelectFireAPI::Mode* a_mode)
{
	if (!a_weapon || !a_mode) {
		return false;
	}
	const auto& weapon = *static_cast<const RE::TESObjectWEAP*>(a_weapon);
	const auto  data = static_cast<const RE::TESObjectWEAP::InstanceData*>(a_data);
	const auto  selector = CarriedSelector(weapon, data);
	const auto  mode = selector.mode != Mode::kFixed ? selector.mode : IsAuto(data ? *data : weapon.weaponData) ? Mode::kFullAuto : Mode::kFixed;
	*a_mode = { static_cast<std::int32_t>(mode), selector.rounds, selector.mode != Mode::kFixed, switchKey };
	return true;
}

extern "C" __declspec(dllexport) bool SelectFire_Next(const void* a_weapon, const void* a_data)
{
	if (!a_weapon || !a_data || loading) {
		return false;
	}
	const auto& weapon = *static_cast<const RE::TESObjectWEAP*>(a_weapon);
	const auto  data = static_cast<const RE::TESObjectWEAP::InstanceData*>(a_data);
	if (InHand(data)) {
		SwitchMode();
		return true;
	}
	const auto selector = CarriedSelector(weapon, data);
	if (selector.mode == Mode::kFixed) {
		return false;
	}
	choices.Set(weapon.GetFormID(), FireModes::Next(selector));
	SwitchSound::Play();
	REX::INFO("weapon {:08X} will be drawn in mode {}", weapon.GetFormID(), static_cast<int>(FireModes::Next(selector)));
	return true;
}

// F4SE 0.6.23 loads a plugin only if it exports F4SEPlugin_Query as well as F4SEPlugin_Load.
F4SE_PLUGIN_QUERY(const F4SE::QueryInterface* a_f4se, F4SE::PluginInfo* a_info)
{
	a_info->infoVersion = F4SE::PluginInfo::kVersion;
	a_info->name = "SelectFire";
	a_info->version = 17;
	return !a_f4se->IsEditor() && a_f4se->RuntimeVersion() == F4SE::RUNTIME_1_10_163;
}

F4SE_PLUGIN_LOAD(const F4SE::LoadInterface* a_f4se)
{
	if (a_f4se->IsEditor() || a_f4se->RuntimeVersion() != F4SE::RUNTIME_1_10_163) {
		return false;
	}
	Startup::Init(a_f4se, { .trampoline = true, .trampolineSize = 64 });

	// In AIProcess::SetEquippedItem, checked against the 1.10.163 disassembly.
	if (!HookCall(REL::ID(1200276), 0x1CA, EquipGun::Hook, EquipGun::original)) {
		REX::ERROR("this Fallout4.exe is not laid out as expected, so guns may go back to their own mode when equipped");
	}

	REL::Relocation<std::uintptr_t> hud{ RE::HUDMenu::VTABLE[0] };
	Hud::AdvanceMovie::original = hud.write_vfunc(4, Hud::AdvanceMovie::Hook);

	Trigger::Install();

	const auto save = F4SE::GetSerializationInterface();
	save->SetUniqueID('IMSF');
	save->SetSaveCallback([](const F4SE::SerializationInterface* a_save) { choices.Save(a_save); });
	save->SetLoadCallback([](const F4SE::SerializationInterface* a_save) { choices.Load(a_save); });
	save->SetRevertCallback([](const F4SE::SerializationInterface*) { choices.Clear(); });

	F4SE::GetMessagingInterface()->RegisterListener(OnMessage);

	// Returning false would unload the DLL while the game still calls its hook.
	return true;
}
