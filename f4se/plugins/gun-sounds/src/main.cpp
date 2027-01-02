#include "Rounds.h"

#include <Startup.h>

namespace
{
	// MCM's own layout: shipped defaults, then what the player changed. Works without MCM.
	constexpr const char* DEFAULTS_FILE{ ".\\Data\\MCM\\Config\\GunSounds\\settings.ini" };
	constexpr const char* SETTINGS_FILE{ ".\\Data\\MCM\\Settings\\GunSounds.ini" };

	// The ESP has SOUNDS records, from FIRST_SOUND on. Each plays its own file, which is silent until this plugin fills it.
	constexpr const char*   PLUGIN_FILE{ "IronManGunSounds.esp" };
	constexpr RE::TESFormID FIRST_SOUND{ 0x810 };
	constexpr int           SOUNDS{ 400 };

	constexpr const char*   SUBSONIC_FILE{ "GunNoise.esp" };
	constexpr RE::TESFormID SUBSONIC_ID{ 0x800 };

	// Echoes for guns whose own sound is one long loop, whose echo is a loop too. Both in Fallout4.esm, as in Select Fire.
	constexpr RE::TESFormID SINGLE_SHOT_ID{ 0x0875BB };             // RifleCombatPlayer
	constexpr RE::TESFormID SUPPRESSED_SINGLE_SHOT_ID{ 0x02B945 };  // Pistol10mmSilencedPlayer

	std::string FileOf(int a_slot) { return std::format("Data\\Sound\\FX\\IronManGunSounds\\shot{:03}.wav", a_slot); }

	// One family's recording, as settings.ini describes it under the family's name.
	struct Seed
	{
		std::vector<std::string> files;  // under Data, played together
		float                    grains{ 5.5f };
		float                    pitch{ 1.0f };
		float                    trim{ 0.0f };  // dB
		Shot::Eq                 eq{};
	};
	constexpr std::array<const char*, Rounds::FAMILIES> FAMILY_NAMES{ "Pistol", "BigHandgun", "Rifle", "FullRifle", "Fifty", "Shotgun" };

	struct Settings
	{
		bool                               on{ true };
		float                              loudness{ -20.0f };  // of a pistol's loudest 100 ms in the file, in dB
		std::array<Seed, Rounds::FAMILIES> seeds;
		std::string                        open, close;  // recordings of the action
		float                              openFrom{ 0.0f }, openTo{ 0.0f }, closeFrom{ 0.0f }, closeTo{ 0.0f };
		Shot::Settings                     shot;
	};

	// The parts of a list such as "a|b|c".
	std::vector<std::string> Split(const std::string& a_text, char a_by)
	{
		std::vector<std::string> parts;
		for (std::size_t at = 0; at < a_text.size();) {
			const auto end = std::min(a_text.find(a_by, at), a_text.size());
			if (end > at) {
				parts.push_back(a_text.substr(at, end - at));
			}
			at = end + 1;
		}
		return parts;
	}

	std::string ReadText(const char* a_section, const char* a_name)
	{
		std::string value;
		for (const auto file : { DEFAULTS_FILE, SETTINGS_FILE }) {
			std::array<char, 512> text{};
			REX::W32::GetPrivateProfileStringA(a_section, a_name, "", text.data(), static_cast<std::uint32_t>(text.size()), file);
			if (text[0] != '\0') {
				value = text.data();
			}
		}
		return value;
	}

	float ReadNumber(const char* a_section, const char* a_name, float a_default, float a_least, float a_most)
	{
		const auto text = ReadText(a_section, a_name);
		if (text.empty()) {
			return a_default;
		}
		float      number = 0.0f;
		const auto end = text.data() + text.size();
		const auto result = std::from_chars(text.data(), end, number);
		if (result.ec == std::errc{} && result.ptr == end && number >= a_least && number <= a_most) {
			return number;
		}
		REX::WARN("{} must be a number from {} to {}, so {} is used", a_name, a_least, a_most, a_default);
		return a_default;
	}

	Seed LoadSeed(const char* a_family)
	{
		Seed seed;
		seed.files = Split(ReadText(a_family, "sFiles"), '|');
		seed.grains = ReadNumber(a_family, "fGrains", seed.grains, 0.5f, 1000.0f);
		seed.pitch = ReadNumber(a_family, "fPitch", 100.0f, 50.0f, 200.0f) / 100.0f;
		seed.trim = ReadNumber(a_family, "fTrim", seed.trim, -24.0f, 24.0f);
		const auto bands = Split(ReadText(a_family, "sEQ"), ' ');
		for (std::size_t i = 0; i < seed.eq.size() && i < bands.size(); ++i) {
			const auto end = bands[i].data() + bands[i].size();
			if (const auto read = std::from_chars(bands[i].data(), end, seed.eq[i]); read.ec != std::errc{} || read.ptr != end || std::abs(seed.eq[i]) > 24.0f) {
				REX::WARN("sEQ of {} has a band that isn't a number from -24 to 24: {}", a_family, bands[i]);
				seed.eq[i] = 0.0f;
			}
		}
		return seed;
	}

	Settings LoadSettings()
	{
		Settings read;
		read.on = ReadNumber("General", "bOn", 1.0f, 0.0f, 1.0f) != 0.0f;
		read.loudness = ReadNumber("General", "fShotLevel", read.loudness, -40.0f, 0.0f);
		for (std::size_t i = 0; i < read.seeds.size(); ++i) {
			read.seeds[i] = LoadSeed(FAMILY_NAMES[i]);
		}
		read.shot.suppressor = ReadNumber("Suppressor", "fQuieter", read.shot.suppressor, 0.0f, 40.0f);
		read.shot.actionOn = ReadNumber("Action", "bOn", 1.0f, 0.0f, 1.0f) != 0.0f;
		read.shot.action = ReadNumber("Action", "fVolume", read.shot.action, -60.0f, 0.0f);
		read.shot.actionClose = ReadNumber("Action", "fClosesAfter", read.shot.actionClose, 20.0f, 500.0f);
		read.open = ReadText("Action", "sOpenFile");
		read.openFrom = ReadNumber("Action", "fOpenFrom", 0.0f, 0.0f, 10000.0f);
		read.openTo = ReadNumber("Action", "fOpenTo", 0.0f, 0.0f, 10000.0f);
		read.close = ReadText("Action", "sCloseFile");
		read.closeFrom = ReadNumber("Action", "fCloseFrom", 0.0f, 0.0f, 10000.0f);
		read.closeTo = ReadNumber("Action", "fCloseTo", 0.0f, 0.0f, 10000.0f);
		read.shot.crackOn = ReadNumber("Crack", "bOn", 1.0f, 0.0f, 1.0f) != 0.0f;
		read.shot.crack = ReadNumber("Crack", "fVolume", read.shot.crack, -60.0f, 0.0f);
		read.shot.crackLength = ReadNumber("Crack", "fLength", read.shot.crackLength, 20.0f, 2000.0f);
		return read;
	}

	// From a mod's folder or archive, whichever the game would use.
	std::optional<Shot::Sound> ReadSound(const std::string& a_file)
	{
		if (a_file.empty()) {
			return std::nullopt;
		}
		RE::BSResourceNiBinaryStream stream{ a_file.c_str() };
		if (!stream) {
			REX::ERROR("{} was not found", a_file);
			return std::nullopt;
		}
		constexpr std::size_t     MOST{ 32 * 1024 * 1024 };
		std::vector<std::uint8_t> bytes;
		for (std::array<std::uint8_t, 65536> part; bytes.size() < MOST;) {
			const auto count = stream.DoRead(part.data(), part.size());
			if (count == 0) {
				break;
			}
			bytes.insert(bytes.end(), part.data(), part.data() + count);
		}
		auto sound = Shot::ReadWav(bytes);
		if (!sound || sound->Length() == 0) {
			REX::ERROR("{} is not an uncompressed WAV file", a_file);
			return std::nullopt;
		}
		return sound;
	}

	// Test copies of the game can run beside the player's and share the mod folder, so each fills, and clears, only a
	// block of its own at the top. The player's game has all the files, filled from the bottom.
	struct Block
	{
		static constexpr int SIZE{ 40 };
		int                  first{ 0 }, end{ SOUNDS };
	};

	Block OwnBlock()
	{
		const auto folder = Startup::CopyFolder();  // "AITests/copy-<n>/" in a test copy
		int        copy = 0;
		if (const auto at = folder.rfind('-'); at != std::string::npos) {
			std::from_chars(folder.data() + at + 1, folder.data() + folder.size(), copy);
		}
		if (copy < 1 || copy > SOUNDS / Block::SIZE / 2) {
			return {};
		}
		return { SOUNDS - copy * Block::SIZE, SOUNDS - (copy - 1) * Block::SIZE };
	}

	// The shots made in this session. A slot is filled once and never changed, in case the game keeps what it has read.
	class Shots
	{
	public:
		// Reads the settings and the recordings again. Shots made before stay in their slots, unused.
		void Load()
		{
			const std::scoped_lock guard{ lock };
			slots.clear();
			settings = LoadSettings();
			seeds = {};
			if (!settings.on) {
				REX::INFO("switched off");
				return;
			}
			for (std::size_t i = 0; i < seeds.size(); ++i) {
				seeds[i] = Record(FAMILY_NAMES[i], settings.seeds[i]);
			}
			const auto part = [](const std::string& a_file, float a_from, float a_to, bool a_close) {
				if (a_file == "computed") {
					return Shot::Bolt(a_close, RATE);
				}
				const auto sound = ReadSound(a_file);
				return sound ? Shot::Resample(Shot::Cut(*sound, a_from, a_to), 1.0, RATE) : Shot::Sound{};
			};
			open = settings.shot.actionOn ? part(settings.open, settings.openFrom, settings.openTo, false) : Shot::Sound{};
			close = settings.shot.actionOn ? part(settings.close, settings.closeFrom, settings.closeTo, true) : Shot::Sound{};
		}

		// Null if the gun keeps its own sound. Makes the shot if this is the first time, which takes some milliseconds.
		RE::BGSSoundDescriptorForm* Get(const Rounds::Key& a_key)
		{
			const std::scoped_lock guard{ lock };
			if (const auto it = slots.find(a_key); it != slots.end()) {
				return it->second;
			}
			return slots.emplace(a_key, Make(a_key)).first->second;
		}

		// Puts silence back into the files that the last game start filled.
		void Clear()
		{
			const std::scoped_lock guard{ lock };
			const auto             silence = Shot::WriteWav({ RATE, { std::vector<float>(RATE / 100), std::vector<float>(RATE / 100) } });
			int                    cleared = 0;
			for (int slot = block.first; slot < block.end; ++slot) {
				std::error_code error;
				if (const auto size = std::filesystem::file_size(FileOf(slot), error); !error && size > silence.size()) {
					cleared += Write(FileOf(slot), silence);
				}
			}
			REX::INFO("{} shots of the last start cleared", cleared);
		}

	private:
		static constexpr int RATE{ 48000 };

		// A family's recording, ready to shape: its layers together, pitched, equalized, and its loudest 100 ms at 1.
		// Nothing if a layer can't be read, and that family's guns then keep their own sounds.
		static std::optional<Shot::Sound> Record(const char* a_family, const Seed& a_seed)
		{
			std::vector<Shot::Sound> layers;
			for (const auto& file : a_seed.files) {
				const auto sound = ReadSound(file);
				if (!sound) {
					break;
				}
				layers.push_back(Shot::Resample(*sound, a_seed.pitch, RATE));
			}
			if (layers.empty() || layers.size() != a_seed.files.size()) {
				REX::ERROR("no {} recording, so those guns keep their own sounds", a_family);
				return std::nullopt;
			}
			auto mixed = Shot::Mix(layers);
			Shot::TrimLead(mixed);
			Shot::Equalize(mixed, a_seed.eq);
			const float loudness = Shot::Loudness(mixed);
			if (loudness <= 0.0f) {
				REX::ERROR("the {} recording is silent", a_family);
				return std::nullopt;
			}
			for (auto& channel : mixed.channels) {
				for (auto& sample : channel) {
					sample /= loudness;
				}
			}
			REX::INFO("{}: {} and {} more, {} grains, {:.0f}% pitch, {:.2f} s, peak {:.1f} dB over its loudest 100 ms", a_family, a_seed.files.front(),
				a_seed.files.size() - 1, a_seed.grains, a_seed.pitch * 100.0f, static_cast<float>(mixed.Length()) / RATE, 20.0f * std::log10(mixed.Peak()));
			return mixed;
		}

		static bool Write(const std::string& a_path, const std::vector<std::uint8_t>& a_bytes)
		{
			std::ofstream file{ a_path, std::ios::binary | std::ios::trunc };
			file.write(reinterpret_cast<const char*>(a_bytes.data()), static_cast<std::streamsize>(a_bytes.size()));
			file.close();
			return !file.fail();
		}

		RE::BGSSoundDescriptorForm* Make(const Rounds::Key& a_key)
		{
			const auto gun = Rounds::GunOf(a_key);
			const auto entry = Rounds::Lookup(a_key.ammo);
			if (!gun || !entry) {
				return nullptr;
			}
			const auto  family = static_cast<std::size_t>(entry->family);
			const auto& seed = seeds[family];
			if (!seed) {
				return nullptr;
			}
			const auto& own = settings.seeds[family];
			if (next == block.end) {
				REX::WARN("all {} sounds are used, so this gun keeps its own until the next game start", block.end - block.first);
				return nullptr;
			}
			const auto slot = next;
			const auto data = RE::TESDataHandler::GetSingleton();
			const auto record = data ? data->LookupForm<RE::BGSSoundDescriptorForm>(FIRST_SOUND + slot, PLUGIN_FILE) : nullptr;
			if (!record) {
				REX::ERROR("sound {:X} of {} is missing", FIRST_SOUND + slot, PLUGIN_FILE);
				return nullptr;
			}
			const auto start = std::chrono::steady_clock::now();
			auto       shot = Shot::Make(*seed, own.grains, open, close, *gun, settings.shot);
			Shot::Fit(shot, Shot::Gain(settings.loudness + Rounds::FamilyLevel(own.grains) + own.trim));
			if (!Write(FileOf(slot), Shot::WriteWav(shot))) {
				REX::ERROR("{} can't be written", FileOf(slot));
				return nullptr;
			}
			++next;
			constexpr std::array<const char*, 4> MUZZLES{ "bare", "compensator", "brake", "suppressor" };
			REX::INFO("made {}: {}, barrel {:.2f} of the usual, {}, {}, in {} ms", FileOf(slot), a_key.ammo, gun->barrel, MUZZLES[static_cast<std::size_t>(gun->muzzle)],
				gun->round.mach > 1.0f ? "supersonic" : "subsonic", std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now() - start).count());
			return record;
		}

		std::mutex                                         lock;
		Settings                                           settings;
		std::array<std::optional<Shot::Sound>, Rounds::FAMILIES> seeds;
		Shot::Sound                                        open, close;
		std::map<Rounds::Key, RE::BGSSoundDescriptorForm*> slots;
		const Block                                        block{ OwnBlock() };
		int                                                next{ block.first };
	};

	Shots            shots;
	GunParts::Table  table;  // filled once, before any save loads, and only read after that
	RE::BGSListForm* subsonicAmmo{ nullptr };
	std::atomic_bool ready{ false };

	// The attachments of the gun in someone's hands.
	std::vector<std::uint32_t> PartsOf(const RE::Actor& a_actor, const RE::TESForm& a_gun)
	{
		std::vector<std::uint32_t> parts;
		const auto                 inventory = a_actor.inventoryList;
		if (!inventory) {
			return parts;
		}
		const RE::BSAutoReadLock lock{ inventory->rwLock };
		for (const auto& item : inventory->data) {
			if (item.object != &a_gun) {
				continue;
			}
			for (auto stack = item.stackData.get(); stack; stack = stack->nextStack.get()) {
				const auto extra = stack->IsEquipped() && stack->extra ? stack->extra->GetByType<RE::BGSObjectInstanceExtra>() : nullptr;
				if (!extra) {
					continue;
				}
				for (const auto& part : extra->GetIndexData()) {
					if (!part.disabled) {
						parts.push_back(part.objectID);
					}
				}
			}
		}
		return parts;
	}

	RE::BGSSoundDescriptorForm* SoundOf(const RE::Actor& a_actor, const RE::TESForm& a_gun, RE::TESAmmo* a_ammo, bool& a_suppressed)
	{
		auto gun = table.Find(a_gun.GetFormID(), PartsOf(a_actor, a_gun));
		if (!gun || !Rounds::SelectLoaded(*gun, a_ammo ? a_ammo->GetFormID() : 0)) {
			return nullptr;
		}
		const auto usual = Rounds::Find(gun->ammo);
		const bool subsonic = a_ammo && subsonicAmmo ? subsonicAmmo->ContainsItem(a_ammo) : usual && usual->mach <= 1.0f;
		a_suppressed = gun->device == GunParts::Device::kSuppressor;
		return shots.Get(Rounds::KeyOf(*gun, subsonic));
	}

	// The game asks this before each shot too.
	bool IsLoop(const RE::BGSSoundDescriptorForm* a_sound)
	{
		static const REL::Relocation<bool (*)(const RE::BGSSoundDescriptorForm*)> func{ REL::ID(13527) };
		return a_sound && func(a_sound);
	}

	// Logs once for each sound whether the game played it and how long it was. Silence is 10 ms, so this tells whether the
	// game noticed that its file was filled.
	class Listener
	{
	public:
		void Started(const RE::BSSoundHandle& a_handle, const RE::BGSSoundDescriptorForm& a_sound)
		{
			const auto form = a_sound.GetFormID();
			if (!heard.insert(form).second) {
				return;
			}
			// The game knows the length only once the file is loaded.
			std::thread([form, handle = a_handle] {
				std::this_thread::sleep_for(std::chrono::milliseconds(300));
				F4SE::GetTaskInterface()->AddTask([form, handle] { Report(form, handle); });
			}).detach();
		}

	private:
		static void Report(RE::TESFormID a_form, RE::BSSoundHandle a_handle)
		{
			const auto file = FileOf(static_cast<int>((a_form & 0xFFF) - FIRST_SOUND));
			if (a_handle.soundID == static_cast<std::uint32_t>(-1)) {
				REX::INFO("fired {}, but the game started no sound", file);
			} else {
				const bool valid = a_handle.IsValid();
				REX::INFO("fired {}, sound {:X} {}, length {}", file, a_handle.soundID, valid ? "is playing" : "is gone", valid ? a_handle.GetDuration() : 0);
			}
		}

		std::set<RE::TESFormID> heard;
	};

	Listener listener;

	// Starts the sound of one shot and its echo, both from EquippedWeaponData::attackSoundData. For the player's guns that
	// record gets our sound for as long as the call takes; its echoes stay. Nobody else uses the player's records.
	struct FireSound
	{
		static constexpr std::uintptr_t CALL{ 0xE7930F };
		static constexpr std::uintptr_t TARGET{ 0xE6F3C0 };

		static void Hook(RE::EquippedWeaponData* a_equipped, RE::Actor* a_actor, RE::BGSObjectInstance* a_gun)
		{
			const auto own = a_equipped->attackSoundData;
			bool       suppressed = false;
			const auto sound = ready && own && a_actor && a_actor == RE::PlayerCharacter::GetSingleton() && a_gun && a_gun->object ?
			                       SoundOf(*a_actor, *a_gun->object, a_equipped->ammo, suppressed) :
			                       nullptr;
			if (!sound) {
				original(a_equipped, a_actor, a_gun);
				return;
			}
			auto record = const_cast<RE::BGSSoundKeywordMapping*>(own);
			if (IsLoop(own->descriptor)) {
				if (const auto single = RE::TESForm::GetFormByID<RE::BGSSoundKeywordMapping>(suppressed ? SUPPRESSED_SINGLE_SHOT_ID : SINGLE_SHOT_ID)) {
					record = single;
				}
			}
			const auto usual = std::exchange(record->descriptor, sound);
			a_equipped->attackSoundData = record;
			original(a_equipped, a_actor, a_gun);
			a_equipped->attackSoundData = own;
			record->descriptor = usual;
			listener.Started(a_equipped->prevAttack, *sound);  // where the game puts it right after the start
		}

		static inline REL::Relocation<decltype(&Hook)> original;
	};

	bool Install()
	{
		const auto   call = REL::Offset(FireSound::CALL).address();
		std::int32_t distance = 0;
		std::memcpy(&distance, reinterpret_cast<const void*>(call + 1), sizeof(distance));
		if (*reinterpret_cast<const std::uint8_t*>(call) != 0xE8 || call + 5 + distance != REL::Offset(FireSound::TARGET).address()) {
			return false;
		}
		FireSound::original = REL::GetTrampoline().write_call<5>(call, FireSound::Hook);
		return true;
	}

	// Makes the shot of the gun in hand before it is needed, so that the first shot doesn't stutter.
	void Prepare()
	{
		const auto player = RE::PlayerCharacter::GetSingleton();
		const auto process = player ? player->currentProcess : nullptr;
		if (!ready || !process || !process->middleHigh) {
			return;
		}
		std::vector<std::pair<RE::TESForm*, RE::TESAmmo*>> guns;
		{
			const RE::BSAutoLock lock{ process->middleHigh->equippedItemsLock };
			for (const auto& item : process->middleHigh->equippedItems) {
				if (item.item.object && item.item.object->IsWeapon()) {
					// Only a gun has this data, and only a gun is in the table.
					const bool gun = table.Find(item.item.object->GetFormID(), {}).has_value();
					guns.emplace_back(item.item.object, gun && item.data ? static_cast<RE::EquippedWeaponData*>(item.data.get())->ammo : nullptr);
				}
			}
		}
		for (const auto& [gun, ammo] : guns) {
			bool suppressed = false;
			SoundOf(*player, *gun, ammo, suppressed);
		}
	}

	class EquipSink : public RE::BSTEventSink<RE::TESEquipEvent>
	{
		RE::BSEventNotifyControl ProcessEvent(const RE::TESEquipEvent& a_event, RE::BSTEventSource<RE::TESEquipEvent>*) override
		{
			if (a_event.equipped && a_event.actor.get() == RE::PlayerCharacter::GetSingleton()) {
				F4SE::GetTaskInterface()->AddTask(Prepare);
			}
			return RE::BSEventNotifyControl::kContinue;
		}
	};

	// MCM opens from the pause menu and saves each change right away.
	class MenuSink : public RE::BSTEventSink<RE::MenuOpenCloseEvent>
	{
		RE::BSEventNotifyControl ProcessEvent(const RE::MenuOpenCloseEvent& a_event, RE::BSTEventSource<RE::MenuOpenCloseEvent>*) override
		{
			if (a_event.opening || a_event.menuName != std::string_view{ "PauseMenu" }) {
				return RE::BSEventNotifyControl::kContinue;
			}
			static std::filesystem::file_time_type seen{};
			std::error_code                        error;
			if (const auto now = std::filesystem::last_write_time(SETTINGS_FILE, error); !error && now != std::exchange(seen, now)) {
				F4SE::GetTaskInterface()->AddTask([] { shots.Load(), Prepare(); });
			}
			return RE::BSEventNotifyControl::kContinue;
		}
	};

	void Start()
	{
		const auto    data = RE::TESDataHandler::GetSingleton();
		std::ifstream file{ GunParts::FILE_PATH };
		if (!data || !file) {
			REX::ERROR("{} is missing, so nothing was changed", GunParts::FILE_PATH);
			return;
		}
		if (std::ifstream rounds{ R"(Data\F4SE\Plugins\IronMan_GunSounds_Rounds.txt)" }; rounds) {
			const auto errors = Rounds::LoadExtra(rounds);
			REX::INFO("{} additional gun sound rounds, {} conversions, {} invalid lines", Rounds::extra.size(), Rounds::conversions.size(), errors);
		}
		const auto broken = table.Load(file, [&](std::string_view a_plugin, std::uint32_t a_id) { return data->LookupFormID(a_id, a_plugin); });
		if (broken != 0) {
			REX::WARN("{} lines of {} can't be read", broken, GunParts::FILE_PATH);
		}
		subsonicAmmo = data->LookupForm<RE::BGSListForm>(SUBSONIC_ID, SUBSONIC_FILE);
		if (!subsonicAmmo) {
			REX::WARN("{} is missing, so typical bullet speeds decide which rounds crack", SUBSONIC_FILE);
		}
		shots.Clear();
		shots.Load();

		static EquipSink equipSink;
		static MenuSink  menuSink;
		RE::TESEquipEvent::GetEventSource()->RegisterSink(&equipSink);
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

// F4SE 0.6.23 loads a plugin only if it exports F4SEPlugin_Query as well as F4SEPlugin_Load.
F4SE_PLUGIN_QUERY(const F4SE::QueryInterface* a_f4se, F4SE::PluginInfo* a_info)
{
	a_info->infoVersion = F4SE::PluginInfo::kVersion;
	a_info->name = "GunSounds";
	a_info->version = 1;
	return !a_f4se->IsEditor() && a_f4se->RuntimeVersion() == F4SE::RUNTIME_1_10_163;
}

F4SE_PLUGIN_LOAD(const F4SE::LoadInterface* a_f4se)
{
	if (a_f4se->IsEditor() || a_f4se->RuntimeVersion() != F4SE::RUNTIME_1_10_163) {
		return false;
	}
	Startup::Init(a_f4se, { .trampoline = true, .trampolineSize = 64 });
	if (!Install()) {
		REX::ERROR("this Fallout4.exe is not laid out as expected, or another plugin changed it, so nothing was changed");
		return true;
	}

	// Returning false would unload the DLL while the game still calls its hook.
	F4SE::GetMessagingInterface()->RegisterListener(OnMessage);
	return true;
}
