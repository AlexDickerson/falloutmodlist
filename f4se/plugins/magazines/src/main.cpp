#include "Icons.h"
#include "Tracker.h"

#include <Startup.h>

namespace
{
	constexpr const char*      INI_FILE{ ".\\Data\\F4SE\\Plugins\\Magazines.ini" };
	constexpr const char*      LOOSE_GUNS_FILE{ "Data\\F4SE\\Plugins\\Magazines_LooseGuns.txt" };
	constexpr Tracker::Rounds LARGE_MAGAZINE{ 40 };  // more than this counts as large

	std::unordered_set<RE::TESFormID> looseGuns;  // filled once, before any save loads

	struct Settings
	{
		std::size_t magazines{ 4 };
		std::size_t largeMagazines{ 2 };
		float       peaceSeconds{ 5.0f };
		bool        showMagazines{ true };
		bool        showIcons{ true };

		static float ReadNumber(const char* a_name, float a_default, float a_max)
		{
			std::array<char, 32> text{};
			REX::W32::GetPrivateProfileStringA("General", a_name, "", text.data(), static_cast<std::uint32_t>(text.size()), INI_FILE);
			const auto end = text.data() + std::strlen(text.data());
			float      number = a_default;
			const auto result = std::from_chars(text.data(), end, number);
			if (result.ec != std::errc{} || result.ptr != end || !(number >= 0.0f && number <= a_max)) {
				REX::WARN("{} must be a number from 0 to {}, so {} is used", a_name, a_max, a_default);
				return a_default;
			}
			return number;
		}

		void Load()
		{
			magazines = static_cast<std::size_t>(ReadNumber("iMagazines", 4.0f, 50.0f));
			largeMagazines = magazines > 0 ? static_cast<std::size_t>(ReadNumber("iLargeMagazines", 2.0f, 50.0f)) : 0;
			peaceSeconds = ReadNumber("fPeaceSeconds", 5.0f, 600.0f);
			showMagazines = ReadNumber("bShowMagazines", 1.0f, 1.0f) != 0.0f;
			showIcons = ReadNumber("bShowIcons", 1.0f, 1.0f) != 0.0f;
			REX::INFO("{} spare magazines, {} large ones, topped up after {} seconds", magazines, largeMagazines, peaceSeconds);
		}
	};

	// Guns can be equipped, reloaded and saved on different threads. Never held while calling the game.
	std::mutex mutex;
	Settings   settings;
	Tracker    tracker;

	// What the ammo counter should show, for the HUD's own thread. Without slots it shows the number.
	struct Counter
	{
		std::vector<double> full;  // a share from 0 to 1 for each spare magazine with rounds in it
		std::size_t         slots{ 0 };

		bool operator==(const Counter&) const = default;
	};
	Counter counter;

	// True while a save loads, when the engine restores the loaded rounds itself.
	std::atomic_bool loading{ true };

	// Set while the end of a reload animation is handled. The game fills a gun with the same function
	// when it is drawn, and only this tells the two apart.
	thread_local bool reloadFinished{ false };

	// Thrown weapons sit in another equip index.
	const RE::BGSEquipIndex& GunIndex()
	{
		static const REL::Relocation<const RE::BGSEquipIndex*> index{ REL::ID(1148511) };
		return *index;
	}

	// The gun in the player's hands, as an instance that keeps its data alive.
	std::optional<RE::BGSObjectInstance> EquippedGun(const RE::Actor& a_player)
	{
		const auto process = a_player.currentProcess;
		if (!process || !process->middleHigh) {
			return std::nullopt;
		}
		const RE::BSAutoLock lock{ process->middleHigh->equippedItemsLock };
		for (const auto& equipped : process->middleHigh->equippedItems) {
			if (equipped.equipIndex.index == GunIndex().index && equipped.item.object && equipped.item.object->IsWeapon()) {
				return equipped.item;
			}
		}
		return std::nullopt;
	}

	// Nothing for melee weapons, and for fusion cores and other ammo that keeps its charge in the item.
	std::optional<Tracker::Gun> Describe(RE::PlayerCharacter& a_player, const RE::BGSObjectInstance& a_gun)
	{
		const auto ammo = a_player.GetCurrentAmmo(GunIndex());
		if (!ammo || ammo->data.health != 0 || !a_gun.object || !a_gun.object->IsWeapon()) {
			return std::nullopt;
		}
		const auto  instance = static_cast<const RE::TESObjectWEAP::InstanceData*>(a_gun.instanceData.get());
		const auto& data = instance ? *instance : static_cast<const RE::TESObjectWEAP*>(a_gun.object)->weaponData;

		Tracker::Gun gun;
		gun.weapon = a_gun.object->GetFormID();
		gun.ammo = ammo->GetFormID();
		gun.capacity = data.ammoCapacity;
		gun.loaded = a_player.GetCurrentAmmoCount(GunIndex());
		gun.carried = a_player.GetInventoryObjectCount(ammo);
		if (gun.capacity > 1 && !data.flags.any(RE::WEAPON_FLAGS::kChargingReload) && !looseGuns.contains(gun.weapon)) {
			const std::scoped_lock lock{ mutex };
			gun.spares = gun.capacity > LARGE_MAGAZINE ? settings.largeMagazines : settings.magazines;
		}
		return gun;
	}

	std::optional<Tracker::Gun> DescribeEquipped(RE::PlayerCharacter& a_player)
	{
		const auto gun = EquippedGun(a_player);
		return gun ? Describe(a_player, *gun) : std::nullopt;
	}

	std::string ToText(const Tracker::Pouch& a_pouch)
	{
		std::string text;
		for (const auto rounds : a_pouch) {
			text += std::format("{}{}", text.empty() ? "" : " ", rounds);
		}
		return text.empty() ? "none" : text;
	}

	Counter Count(const std::optional<Tracker::Gun>& a_gun)
	{
		Counter result;
		if (a_gun && settings.showMagazines && settings.showIcons && a_gun->spares <= Icons::MOST) {
			result.slots = a_gun->spares;
			if (result.slots > 0) {
				for (const auto rounds : tracker.Spares(*a_gun)) {
					result.full.push_back(static_cast<double>(rounds) / a_gun->capacity);
				}
			}
		}
		return result;
	}

	// Runs on the main thread each frame the game isn't paused.
	struct PlayerUpdate
	{
		static void Hook(RE::PlayerCharacter* a_player, float a_delta)
		{
			original(a_player, a_delta);
			if (loading) {
				return;
			}
			const auto gun = DescribeEquipped(*a_player);
			const bool inCombat = a_player->IsInCombat();

			const std::scoped_lock lock{ mutex };
			switch (tracker.Update(gun, inCombat, a_delta)) {
			case Tracker::Change::kStarted:
				REX::INFO("tracking starts, {}", inCombat ? "in combat" : "shot fired");
				if (gun && gun->spares > 0) {
					REX::INFO("gun {:08X}, ammo {:08X}: {} loaded, spares {}", gun->weapon, gun->ammo, gun->loaded, ToText(tracker.Spares(*gun)));
				}
				break;
			case Tracker::Change::kEnded:
				REX::INFO("peace, magazines are topped up");
				break;
			default:
				break;
			}
			counter = Count(gun);
		}

		static inline REL::Relocation<decltype(&Hook)> original;
	};

	// The animation event at the end of a reload. Every actor passes through here.
	struct ReloadComplete
	{
		static bool Hook(void* a_handler, RE::Actor* a_actor, const RE::BSFixedString& a_event)
		{
			const bool before = std::exchange(reloadFinished, true);
			const bool result = original(a_handler, a_actor, a_event);
			reloadFinished = before;
			return result;
		}

		static inline REL::Relocation<decltype(&Hook)> original;
	};

	// Fills the player's gun, after a reload and when it is drawn. The game can already cap how many
	// rounds go in, which it uses for guns on a quick key.
	struct FillGun
	{
		static bool Hook(RE::PlayerCharacter* a_player, const RE::BGSObjectInstance& a_weapon, std::uint32_t a_equipIndex)
		{
			if (!loading && a_equipIndex == GunIndex().index) {
				if (const auto gun = Describe(*a_player, a_weapon)) {
					const std::scoped_lock lock{ mutex };
					const auto             rounds = reloadFinished ? tracker.Reload(*gun) : tracker.Draw(gun->weapon, gun->ammo);
					if (rounds) {
						a_player->equippingAmmoCount = static_cast<std::int32_t>(*rounds);
					}
					if (tracker.GetState().tracking) {
						REX::INFO("gun {:08X}, ammo {:08X} {}: {} loaded before, {} now, spares {}", gun->weapon, gun->ammo,
							reloadFinished ? "reloaded" : "drawn", gun->loaded, rounds ? std::to_string(*rounds) : "filled by the game",
							gun->spares > 0 ? ToText(tracker.Spares(*gun)) : "not used");
					}
				}
			}
			return original(a_player, a_weapon, a_equipIndex);
		}

		static inline REL::Relocation<decltype(&Hook)> original;
	};
	static_assert(offsetof(RE::PlayerCharacter, equippingAmmoCount) == 0xD88);

	// A reload is allowed only if more ammo is carried than loaded. Answering 0 refuses it.
	struct ReloadCheck
	{
		static std::uint32_t Hook(RE::TESObjectREFR* a_owner, const RE::TESBoundObject* a_ammo)
		{
			const auto player = RE::PlayerCharacter::GetSingleton();
			if (player && a_owner == player && !loading) {
				if (const auto gun = DescribeEquipped(*player)) {
					const std::scoped_lock lock{ mutex };
					if (!tracker.CanReload(*gun)) {
						return 0;
					}
				}
			}
			return original(a_owner, a_ammo);
		}

		static inline std::uint32_t (*original)(RE::TESObjectREFR*, const RE::TESBoundObject*){ nullptr };
	};

	// The ammo counter shows carried minus loaded rounds as the reserve. This makes that the number of
	// spare magazines.
	struct ReserveCount
	{
		static std::uint32_t Hook(RE::TESObjectREFR* a_owner, const RE::TESBoundObject* a_ammo)
		{
			const auto player = RE::PlayerCharacter::GetSingleton();
			if (player && a_owner == player && !loading) {
				if (const auto gun = DescribeEquipped(*player); gun && gun->spares > 0) {
					const std::scoped_lock lock{ mutex };
					if (settings.showMagazines) {
						return gun->loaded + static_cast<std::uint32_t>(tracker.Spares(*gun).size());
					}
				}
			}
			return original(a_owner, a_ammo);
		}

		static inline std::uint32_t (*original)(RE::TESObjectREFR*, const RE::TESBoundObject*){ nullptr };
	};

	// Magazine icons in place of the reserve number. The interface file stays as it is, whoever made it.
	namespace Hud
	{
		using Scaleform::GFx::Value;

		constexpr const char* ICONS_NAME{ "ironManMagazines" };

		// The game's own object for the ammo counter. It leads to the clip wherever the interface has put it.
		Value* FindCounter(const RE::HUDMenu& a_menu)
		{
			static const auto vtable = RE::VTABLE::HUDAmmoCounter[0].address();
			for (const auto& part : a_menu.hudObjects) {
				if (part && *reinterpret_cast<const std::uintptr_t*>(part.get()) == vtable) {
					return part.get();
				}
			}
			return nullptr;
		}

		// White, because the HUD tints the whole counter in its own color.
		void Draw(Value& a_graphics, const Icons::Shape& a_shape)
		{
			const std::array<Value, 2> fill{ Value(0xFFFFFFu), Value(1.0) };
			a_graphics.Invoke("beginFill", fill);
			for (const auto& contour : a_shape) {
				for (std::size_t i = 0; i < contour.size(); ++i) {
					const std::array<Value, 2> point{ Value(contour[i][0]), Value(contour[i][1]) };
					a_graphics.Invoke(i == 0 ? "moveTo" : "lineTo", point);
				}
			}
			a_graphics.Invoke("endFill");
		}

		// The game copies only the area of the counter to the screen. That area grows with what is in the clip.
		bool AddIcons(Scaleform::GFx::Movie& a_movie, Value& a_clip, Value& a_icons)
		{
			a_movie.CreateObject(&a_icons, "flash.display.Sprite");
			return a_icons.IsObject() && a_clip.Invoke("addChild", std::array<Value, 1>{ a_icons }) && a_clip.SetMember(ICONS_NAME, a_icons);
		}

		// False if the icons can't be shown, so that it isn't tried again and the number stays.
		bool Show(const RE::HUDMenu& a_menu, const Counter& a_counter, bool a_redraw)
		{
			auto* const clip = FindCounter(a_menu);
			Value       number;
			if (!clip || !clip->IsObject() || !a_menu.uiMovie || !clip->GetMember("ReserveCount_tf", &number) || !number.IsObject()) {
				REX::ERROR("the HUD has no ammo counter as expected, so the number stays");
				return false;
			}

			const bool show = a_counter.slots > 0;
			Value      icons;
			if (!clip->GetMember(ICONS_NAME, &icons) || !icons.IsObject()) {
				if (!show) {
					return true;
				}
				if (!AddIcons(*a_menu.uiMovie, *clip, icons)) {
					REX::ERROR("could not add the icons to the ammo counter, so the number stays");
					return false;
				}
				REX::INFO("added the icons to the ammo counter");
			}
			if (show && a_redraw) {
				Value graphics;
				if (!icons.GetMember("graphics", &graphics) || !graphics.IsObject()) {
					REX::ERROR("could not draw the icons, so the number stays");
					return false;
				}
				graphics.Invoke("clear");
				for (const auto& shape : Icons::Draw(a_counter.full, a_counter.slots)) {
					Draw(graphics, shape);
				}
			}
			// A HUD layout can move and scale the number.
			for (const auto* name : { "x", "y", "scaleX", "scaleY", "rotation" }) {
				if (Value value; number.GetMember(name, &value)) {
					icons.SetMember(name, value);
				}
			}
			icons.SetMember("visible", show);
			number.SetMember("visible", !show);
			return true;
		}

		// Runs each time the HUD updates, on the thread that may touch it.
		struct AdvanceMovie
		{
			static void Hook(RE::HUDMenu* a_menu, float a_seconds, std::uint64_t a_time)
			{
				original(a_menu, a_seconds, a_time);

				constexpr float    REFRESH_SECONDS{ 0.5f };  // the layout can change at any time
				static Counter     shown;
				static float       age{ 0.0f };
				static const void* movie{ nullptr };
				static bool        failed{ false };

				const bool newMovie = movie != a_menu->uiMovie.get();
				if (newMovie) {  // a new HUD starts without icons
					movie = a_menu->uiMovie.get();
					failed = false;
				}
				if (failed) {
					return;
				}

				Counter wanted;
				{
					const std::scoped_lock lock{ mutex };
					wanted = counter;
				}
				const bool changed = newMovie || wanted != shown;
				age += a_seconds;
				if (!changed && age < REFRESH_SECONDS) {
					return;
				}
				age = 0.0f;
				failed = !Show(*a_menu, wanted, changed);
				shown = std::move(wanted);
			}

			static inline REL::Relocation<decltype(&Hook)> original;
		};
	}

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

	void LoadLooseGuns()
	{
		std::ifstream file{ LOOSE_GUNS_FILE };
		if (!file) {
			REX::ERROR("{} is missing, so shotguns and revolvers get magazines too", LOOSE_GUNS_FILE);
			return;
		}
		const auto  data = RE::TESDataHandler::GetSingleton();
		std::size_t missing = 0;
		for (std::string line; std::getline(file, line);) {
			const auto first = line.find('|');
			if (line.starts_with('#') || first == std::string::npos) {
				continue;
			}
			RE::TESFormID formID = 0;
			std::from_chars(line.data() + first + 1, line.data() + line.size(), formID, 16);
			const auto gun = data ? data->LookupForm<RE::TESObjectWEAP>(formID, line.substr(0, first)) : nullptr;
			if (gun) {
				looseGuns.insert(gun->GetFormID());
			} else {
				++missing;
			}
		}
		REX::INFO("{} guns reload from loose ammo, {} not in this game", looseGuns.size(), missing);
	}

	void LoadSettings()
	{
		const std::scoped_lock lock{ mutex };
		settings.Load();
		tracker.peaceSeconds = settings.peaceSeconds;
	}

	// A fight can be saved and loaded, so its magazines are too. Without this, loading would top them up.
	namespace Save
	{
		constexpr std::uint32_t RECORD{ 'MAGS' };
		constexpr std::uint32_t VERSION{ 1 };
		constexpr std::uint32_t MAX_ENTRIES{ 10000 };  // more means the data is broken

		void Write(const F4SE::SerializationInterface* a_save)
		{
			const std::scoped_lock lock{ mutex };
			const auto&            state = tracker.GetState();
			if (!state.tracking) {
				return;
			}
			if (!a_save->OpenRecord(RECORD, VERSION)) {
				REX::ERROR("could not save the magazines");
				return;
			}
			const auto write = [&](std::size_t a_value) { a_save->WriteRecordData(static_cast<std::uint32_t>(a_value)); };
			write(state.loaded.size());
			for (const auto& [weapon, loaded] : state.loaded) {
				write(weapon);
				write(loaded.ammo);
				write(loaded.rounds);
			}
			write(state.pouches.size());
			for (const auto& [key, pouch] : state.pouches) {
				write(key.first);
				write(key.second);
				write(pouch.size());
				for (const auto rounds : pouch) {
					write(rounds);
				}
			}
		}

		void Read(const F4SE::SerializationInterface* a_save)
		{
			Tracker::State state;
			std::uint32_t  type = 0, version = 0, length = 0;
			while (a_save->GetNextRecordInfo(type, version, length)) {
				if (type != RECORD || version != VERSION) {
					continue;
				}
				bool       ok = true;
				const auto read = [&]() {
					std::uint32_t value = 0;
					ok = ok && a_save->ReadRecordData(value) == sizeof(value);
					return ok ? value : 0;
				};
				const auto readCount = [&]() {
					const auto count = read();
					ok = ok && count <= MAX_ENTRIES;
					return ok ? count : 0;
				};
				// The load order may have changed since the save. 0 if the form is gone.
				const auto readForm = [&]() { return a_save->ResolveFormID(read()).value_or(0); };

				for (auto count = readCount(); ok && count > 0; --count) {
					const auto      weapon = readForm();
					Tracker::Loaded loaded;
					loaded.ammo = readForm();
					loaded.rounds = read();
					if (ok && weapon != 0 && loaded.ammo != 0) {
						state.loaded[weapon] = loaded;
					}
				}
				for (auto count = readCount(); ok && count > 0; --count) {
					const auto     weapon = readForm();
					const auto     ammo = readForm();
					Tracker::Pouch pouch;
					for (auto size = readCount(); ok && size > 0; --size) {
						pouch.push_back(read());
					}
					if (ok && weapon != 0 && ammo != 0) {
						state.pouches[{ weapon, ammo }] = std::move(pouch);
					}
				}
				state.tracking = ok;
				if (!ok) {
					REX::WARN("the saved magazines could not be read, so all are full");
					state = {};
				}
			}
			const std::scoped_lock lock{ mutex };
			tracker.SetState(std::move(state));
		}

		void Revert(const F4SE::SerializationInterface*)
		{
			const std::scoped_lock lock{ mutex };
			tracker.SetState({});
		}
	}

	void InstallHooks()
	{
		// Checked against the 1.10.163 disassembly: the condition for the reload action, which Ammo Switch
		// hooks too, and the function that feeds the ammo counter.
		const bool reload = HookCall(REL::ID(1089596), 0x16F, ReloadCheck::Hook, ReloadCheck::original);
		const bool counter = HookCall(REL::ID(1377943), 0xF2, ReserveCount::Hook, ReserveCount::original);
		if (!reload || !counter) {
			REX::ERROR("this Fallout4.exe is not laid out as expected: reload {}, counter {}", reload, counter);
		}

		REL::Relocation<std::uintptr_t> player{ RE::PlayerCharacter::VTABLE[0] };
		PlayerUpdate::original = player.write_vfunc(0xCF, PlayerUpdate::Hook);
		FillGun::original = player.write_vfunc(0xEF, FillGun::Hook);
		REL::Relocation<std::uintptr_t> hud{ RE::HUDMenu::VTABLE[0] };
		Hud::AdvanceMovie::original = hud.write_vfunc(4, Hud::AdvanceMovie::Hook);
		REL::Relocation<std::uintptr_t> handler{ RE::VTABLE::ReloadCompleteHandler[0] };
		ReloadComplete::original = handler.write_vfunc(0x1, ReloadComplete::Hook);
	}

	void OnMessage(F4SE::MessagingInterface::Message* a_message)
	{
		switch (a_message->type) {
		case F4SE::MessagingInterface::kGameDataReady:
			if (static bool started = false; a_message->data && !std::exchange(started, true)) {
				LoadLooseGuns();
				LoadSettings();
			}
			break;
		case F4SE::MessagingInterface::kPreLoadGame:
			loading = true;
			break;
		case F4SE::MessagingInterface::kPostLoadGame:
		case F4SE::MessagingInterface::kNewGame:
			LoadSettings();
			loading = false;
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
	a_info->name = "Magazines";
	a_info->version = 2;
	return !a_f4se->IsEditor() && a_f4se->RuntimeVersion() == F4SE::RUNTIME_1_10_163;
}

F4SE_PLUGIN_LOAD(const F4SE::LoadInterface* a_f4se)
{
	if (a_f4se->IsEditor() || a_f4se->RuntimeVersion() != F4SE::RUNTIME_1_10_163) {
		return false;
	}
	Startup::Init(a_f4se, { .trampoline = true, .trampolineSize = 64 });

	// They do nothing until a game has loaded.
	InstallHooks();

	const auto save = F4SE::GetSerializationInterface();
	save->SetUniqueID('IMMG');
	save->SetSaveCallback(Save::Write);
	save->SetLoadCallback(Save::Read);
	save->SetRevertCallback(Save::Revert);

	F4SE::GetMessagingInterface()->RegisterListener(OnMessage);

	// Returning false would unload the DLL while the game still calls its hooks.
	return true;
}
