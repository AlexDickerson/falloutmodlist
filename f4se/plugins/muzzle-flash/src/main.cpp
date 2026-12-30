#include "Flash.h"

#include <Startup.h>

namespace
{
	// MCM's own layout: shipped defaults, then what the player changed. Works without MCM.
	constexpr const char* DEFAULTS_FILE{ ".\\Data\\MCM\\Config\\MuzzleFlash\\settings.ini" };
	constexpr const char* SETTINGS_FILE{ ".\\Data\\MCM\\Settings\\MuzzleFlash.ini" };

	// In the order of GunParts::Device.
	constexpr std::array<const char*, 5> DEVICE_NAMES{ "Bare", "FlashHider", "Compensator", "Brake", "Suppressor" };

	GunParts::Table  table;  // filled once, before any save loads, and only read after that
	std::atomic_bool ready{ false };

	std::shared_mutex          settingsLock;
	Flash::Settings            settings;
	std::atomic<std::uint32_t> settingsRead{ 0 };  // counts up each time, so that flashes made before are done again
	std::atomic<int>           testVariant{ 0 };   // TEST BUILD ONLY: 1 centers the particles, 2 keeps the flash's shape

	// The flash of one gun in someone's hands. The game makes it at the first shot and keeps it until the gun is put
	// away. Checked against the 1.10.163 disassembly of its constructor (ID 1114152), which leaves the gaps alone.
	struct MuzzleFlash
	{
		bool                          active;          // 00
		bool                          shown;           // 01
		bool                          updateLight;     // 02
		float                         untilNext;       // 04
		float                         left;            // 08
		float                         mark;            // 0C - a gap, used by this plugin, see Mark
		RE::NiPointer<RE::NiAVObject> model;           // 10
		RE::NiAVObject*               fireNode;        // 18 - NiPointer; not one here because Place lends another
		RE::NiPointer<RE::NiLight>    light;           // 20
		RE::BGSProjectile*            projectile;      // 28
		RE::TESObjectWEAP*            gun;             // 30
		RE::ObjectRefHandle           shooter;         // 38
		std::uint32_t                 markCheck;       // 3C - a gap, used by this plugin
	};
	static_assert(offsetof(MuzzleFlash, mark) == 0x0C);
	static_assert(offsetof(MuzzleFlash, fireNode) == 0x18);
	static_assert(offsetof(MuzzleFlash, projectile) == 0x28);
	static_assert(offsetof(MuzzleFlash, markCheck) == 0x3C);
	static_assert(sizeof(MuzzleFlash) == 0x40);

	// The constructor hook clears both gaps. The check also invalidates old looks when settings change.
	namespace Mark
	{
		std::shared_mutex        lock;
		std::vector<Flash::Look> looks;

		std::uint32_t CheckOf(std::uint32_t a_index) { return Flash::CheckOf(a_index, settingsRead.load()); }

		std::optional<Flash::Look> Read(const MuzzleFlash& a_flash)
		{
			const auto             index = std::bit_cast<std::uint32_t>(a_flash.mark);
			const std::shared_lock guard{ lock };
			return index < looks.size() && a_flash.markCheck == CheckOf(index) ? std::optional{ looks[index] } : std::nullopt;
		}

		void Write(MuzzleFlash& a_flash, const Flash::Look& a_look)
		{
			const std::unique_lock guard{ lock };
			auto                   it = std::ranges::find(looks, a_look);
			if (it == looks.end()) {
				it = looks.insert(looks.end(), a_look);
			}
			const auto index = static_cast<std::uint32_t>(it - looks.begin());
			a_flash.mark = std::bit_cast<float>(index);
			a_flash.markCheck = CheckOf(index);
		}
	}

	float ReadNumber(const char* a_section, const char* a_name, float a_default, float a_max)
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
				REX::WARN("{} must be a number from 0 to {}, so {} is used", a_name, a_max, value);
			}
		}
		return value;
	}

	void LoadSettings()
	{
		constexpr float MOST_PERCENT{ 300.0f };

		Flash::Settings read;
		for (std::size_t i = 0; i < DEVICE_NAMES.size(); ++i) {
			auto& device = read.devices[i];
			device.size = ReadNumber("Size", std::format("f{}", DEVICE_NAMES[i]).c_str(), device.size * 100.0f, MOST_PERCENT) / 100.0f;
			device.light = ReadNumber("Light", std::format("f{}", DEVICE_NAMES[i]).c_str(), device.light * 100.0f, MOST_PERCENT) / 100.0f;
		}
		read.barrel = ReadNumber("General", "fBarrel", read.barrel * 100.0f, 200.0f) / 100.0f;
		read.jets = ReadNumber("General", "bJets", read.jets, 1.0f) != 0.0f;
		read.everyone = ReadNumber("General", "bEveryone", read.everyone, 1.0f) != 0.0f;

		testVariant = static_cast<int>(ReadNumber("General", "iTest", 0.0f, 2.0f));

		const std::unique_lock guard{ settingsLock };
		settings = read;
		++settingsRead;
	}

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

	// The game gives the light its color and reach once, when it makes the flash, and only switches it on and off after that.
	void SetLight(const MuzzleFlash& a_flash, float a_amount)
	{
		const auto form = a_flash.projectile->data.muzzleFlashLight;
		if (!a_flash.light || !form) {
			return;
		}
		const auto  channel = [&](int a_shift) { return static_cast<float>(form->data.color >> a_shift & 0xFF) / 255.0f; };
		const float brightness = form->data.flags.all(RE::OBJ_LIGH::Flag::kNegative) ? -a_amount : a_amount;
		a_flash.light->diff = { channel(0) * brightness, channel(8) * brightness, channel(16) * brightness };
		a_flash.light->SetRadius(std::max(1.0f, static_cast<float>(form->data.radius) * std::sqrt(a_amount)));
	}

	// TEST BUILD ONLY: moves every particle system of the flash's model onto the barrel's line.
	void Center(RE::NiAVObject& a_object)
	{
		if (a_object.IsParticleSystem()) {
			REX::INFO("particle system {} at x {:.2f}, y {:.2f}, z {:.2f}", a_object.GetName().c_str(), a_object.local.translate.x,
				a_object.local.translate.y, a_object.local.translate.z);
			a_object.local.translate.x = 0.0f;
		}
		if (const auto node = a_object.IsNode()) {
			for (const auto& child : node->children) {
				if (child) {
					Center(*child);
				}
			}
		}
	}

	// At every shot, because a muzzle device can be swapped while the gun stays in hand and keeps its flash.
	void Prepare(MuzzleFlash& a_flash, const RE::Actor& a_shooter)
	{
		if (!a_flash.projectile || !a_flash.gun) {
			return;
		}
		Flash::Settings now;
		{
			const std::shared_lock guard{ settingsLock };
			now = settings;
		}

		Flash::Look look;
		const auto  model = a_flash.projectile->muzzleFlashModel.GetModel();
		const auto  gun = now.everyone || &a_shooter == RE::PlayerCharacter::GetSingleton() ?
		                      table.Find(a_flash.gun->GetFormID(), PartsOf(a_shooter, *a_flash.gun)) :
		                      std::nullopt;
		if (gun && Flash::IsPowder(gun->ammo)) {
			look = Flash::LookOf(*gun, model ? model : "", now);
		}
		if (testVariant == 2) {
			look.size *= std::cbrt(look.width * look.length * look.height);
			look.width = look.length = look.height = 1.0f;
		}
		if (testVariant == 1 && a_flash.model && look != Flash::Look{}) {
			Center(*a_flash.model);
		}
		if (Mark::Read(a_flash) == look) {
			return;
		}
		SetLight(a_flash, look.light);
		Mark::Write(a_flash, look);
		REX::INFO("{:08X} with gun {:08X}: {}, barrel {:.2f} of the usual length, flash {} at size {:.2f}, light {:.2f}",
			a_shooter.GetFormID(), a_flash.gun->GetFormID(), gun ? DEVICE_NAMES[static_cast<std::size_t>(gun->device)] : "not in the list",
			gun ? gun->Length() : 1.0f, model ? model : "none", look.size, look.light);
	}

	// Each row of the matrix is where one of the gun's own directions points: right, forward and up.
	void Shape(RE::NiTransform& a_place, const Flash::Look& a_look)
	{
		auto& [right, forward, up] = a_place.rotate.entry;
		const auto mix = [](const RE::NiPoint4& a_left, float a_leftShare, const RE::NiPoint4& a_right, float a_rightShare) {
			return RE::NiPoint4{ a_left.x * a_leftShare + a_right.x * a_rightShare, a_left.y * a_leftShare + a_right.y * a_rightShare,
				a_left.z * a_leftShare + a_right.z * a_rightShare, a_left.w };
		};
		const float angle = a_look.tilt * std::numbers::pi_v<float> / 180.0f;
		const auto  oldForward = forward;
		const auto  oldUp = up;
		right = mix(right, a_look.width, right, 0.0f);
		forward = mix(oldForward, std::cos(angle) * a_look.length, oldUp, std::sin(angle) * a_look.length);
		up = mix(oldUp, std::cos(angle) * a_look.height, oldForward, -std::sin(angle) * a_look.height);
		a_place.scale *= a_look.size;
	}

	// Checks that the game's code is what this was written for, or not changed by another plugin.
	bool ReplaceCall(std::uint64_t a_function, std::ptrdiff_t a_offset, std::uint64_t a_target, bool a_write, std::uintptr_t a_hook = 0)
	{
		const auto   call = REL::ID(a_function).address() + a_offset;
		std::int32_t distance = 0;
		std::memcpy(&distance, reinterpret_cast<const void*>(call + 1), sizeof(distance));
		if (*reinterpret_cast<const std::uint8_t*>(call) != 0xE8 || call + 5 + distance != REL::ID(a_target).address()) {
			return false;
		}
		if (a_write) {
			REL::GetTrampoline().write_call<5>(call, a_hook);
		}
		return true;
	}

	// An actor's shot asks for the flash of the gun, which is made if there is none yet.
	struct GetFlash
	{
		static constexpr std::uint64_t  FUNCTION{ 962811 };
		static constexpr std::ptrdiff_t CALL{ 0x49 };
		static constexpr std::uint64_t  TARGET{ 1303576 };

		static MuzzleFlash* Hook(void* a_middleHigh, RE::Projectile* a_shot, RE::TESObjectREFR* a_shooter)
		{
			static const REL::Relocation<decltype(&Hook)> original{ REL::ID(TARGET) };
			const auto                                    flash = original(a_middleHigh, a_shot, a_shooter);
			if (ready && flash && a_shooter && a_shooter->IsActor()) {
				Prepare(*flash, static_cast<const RE::Actor&>(*a_shooter));
			}
			return flash;
		}
	};

	// UNVERIFIED in game. In 1.10.163 GetFlash's target allocates 0x40 bytes, calls the constructor at
	// 0xE78219 with the block, shot and shooter, then stores the returned pointer at +0x28.
	struct Construct
	{
		static constexpr std::uint64_t  FUNCTION{ GetFlash::TARGET };
		static constexpr std::ptrdiff_t CALL{ 0x79 };       // UNVERIFIED: 0xE781A0 + 0x79
		static constexpr std::uint64_t  TARGET{ 1114152 };  // UNVERIFIED: 0xFC6EF0

		static MuzzleFlash* Hook(MuzzleFlash* a_flash, RE::Projectile* a_shot, RE::TESObjectREFR* a_shooter)
		{
			static const REL::Relocation<decltype(&Hook)> original{ REL::ID(TARGET) };
			const auto flash = original(a_flash, a_shot, a_shooter);
			if (flash) {
				Flash::ResetMark(flash->mark, flash->markCheck);
			}
			return flash;
		}
	};

	// Every frame, the game puts the flash where the muzzle is, with the muzzle's size and directions.
	struct Place
	{
		static constexpr std::uint64_t  FUNCTION{ 447431 };
		static constexpr std::ptrdiff_t CALL{ 0x29 };
		static constexpr std::uint64_t  TARGET{ 1311341 };

		static void Hook(MuzzleFlash* a_flash, RE::TESObjectREFR* a_shooter, bool a_update)
		{
			static const REL::Relocation<decltype(&Hook)> original{ REL::ID(TARGET) };
			const auto                                    muzzle = a_flash->fireNode;
			const auto                                    look = muzzle ? Mark::Read(*a_flash) : std::nullopt;
			if (!look || *look == Flash::Look{}) {
				original(a_flash, a_shooter, a_update);
				return;
			}
			// The function reads nothing but the place of the muzzle, so it gets a stand-in with another size and shape.
			// The real one belongs to the gun.
			constexpr auto PLACE = offsetof(RE::NiAVObject, world);
			static_assert(PLACE == 0x70);
			alignas(0x10) std::array<std::byte, PLACE + sizeof(RE::NiTransform)> standIn{};

			auto place = muzzle->world;
			Shape(place, *look);
			std::memcpy(standIn.data() + PLACE, &place, sizeof(place));
			a_flash->fireNode = reinterpret_cast<RE::NiAVObject*>(standIn.data());
			original(a_flash, a_shooter, a_update);
			a_flash->fireNode = muzzle;
		}
	};

	template <class T>
	bool Check()
	{
		return ReplaceCall(T::FUNCTION, T::CALL, T::TARGET, false);
	}

	template <class T>
	void Install()
	{
		ReplaceCall(T::FUNCTION, T::CALL, T::TARGET, true, reinterpret_cast<std::uintptr_t>(&T::Hook));
	}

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
		const auto    data = RE::TESDataHandler::GetSingleton();
		std::ifstream file{ GunParts::FILE_PATH };
		if (!data || !file) {
			REX::ERROR("{} is missing, so nothing was changed", GunParts::FILE_PATH);
			return;
		}
		const auto broken = table.Load(file, [&](std::string_view a_plugin, std::uint32_t a_id) {
			return data->LookupFormID(a_id, a_plugin);
		});
		if (broken != 0) {
			REX::WARN("{} lines of {} can't be read", broken, GunParts::FILE_PATH);
		}
		REX::INFO("{} guns and {} muzzle parts", table.Guns(), table.Muzzles());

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

// F4SE 0.6.23 loads a plugin only if it exports F4SEPlugin_Query as well as F4SEPlugin_Load.
F4SE_PLUGIN_QUERY(const F4SE::QueryInterface* a_f4se, F4SE::PluginInfo* a_info)
{
	a_info->infoVersion = F4SE::PluginInfo::kVersion;
	a_info->name = "MuzzleFlash";
	a_info->version = 2;
	return !a_f4se->IsEditor() && a_f4se->RuntimeVersion() == F4SE::RUNTIME_1_10_163;
}

F4SE_PLUGIN_LOAD(const F4SE::LoadInterface* a_f4se)
{
	if (a_f4se->IsEditor() || a_f4se->RuntimeVersion() != F4SE::RUNTIME_1_10_163) {
		return false;
	}
	Startup::Init(a_f4se, { .trampoline = true, .trampolineSize = 64 });
	if (!Check<GetFlash>() || !Check<Construct>() || !Check<Place>()) {
		REX::ERROR("this Fallout4.exe is not laid out as expected, or another plugin changed it, so nothing was changed");
		return true;
	}
	Install<Construct>();
	Install<GetFlash>();
	Install<Place>();

	// Returning false would unload the DLL while the game still calls its hooks.
	F4SE::GetMessagingInterface()->RegisterListener(OnMessage);
	return true;
}
