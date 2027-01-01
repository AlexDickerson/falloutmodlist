#include "Radial.h"

#include "Json.h"
#include "Models.h"
#include "Wheel.h"

#include <GameThread.h>
#include <GunLightsAPI.h>
#include <NightVisionAPI.h>
#include <RigAPI.h>
#include <SelectFireAPI.h>

#include <chrono>

// The PrismaUI header brings in Windows.h. Without this its ERROR macro breaks REX::ERROR.
#define NOGDI
#include "PrismaUI_F4_API.h"

namespace
{
	using Clock = std::chrono::steady_clock;

	constexpr const char*   PAGE{ "FieldInventory/radial.html" };
	constexpr const char*   DEFAULTS_FILE{ ".\\Data\\MCM\\Config\\FieldInventory\\settings.ini" };
	constexpr const char*   SETTINGS_FILE{ ".\\Data\\MCM\\Settings\\FieldInventory.ini" };
	constexpr RE::TESFormID STIMPAK{ 0x00023736 };

	constexpr std::int32_t FAVORITES{ -1 };  // whatever key the player has given the game's favorites

	// Windows virtual key codes, in the order of the dropdown in MCM's config.json.
	constexpr std::array<std::int32_t, 15> KEYS{ 0, FAVORITES, 'Q', 'B', 'F', 'G', 'H', 'K', 'O', 'T', 'V', 'X', 'Z', 0x14, 0xA4 };

	// 5 is the Stimpak, 6 and up are the rig's consumable pouches.
	constexpr std::int32_t  FIRST_AID_KEY{ '5' };
	constexpr std::uint32_t AID_KEYS{ 5 };  // 5 to 9

	Radial::Panel     panel{};
	PrismaView        view{ 0 };
	std::atomic_bool  pageReady{ false };
	std::string       sent;  // what the page has, only used in tasks
	NightVisionAPI::Read readVision{};
	GunLightsAPI::Read  readLights{ nullptr };
	SelectFireAPI::Read readMode{ nullptr };
	RigAPI::State       rigState{ nullptr };
	RigAPI::AidItem     rigAid{ nullptr };

	std::atomic<std::int32_t> wheelKey{ 0 };
	std::atomic<float>        speed{ 1.0F };
	std::atomic_bool          aidKeys{ true };

	std::atomic_bool open{ false };   // from the press of the key until it is let go
	bool             taken{ false };  // the key's events are ours until it comes up. Input only

	// The mouse comes from the game's input, the rest from its workers.
	std::mutex        mutex;
	Wheel::Pointer    pointer;
	Clock::time_point lastKey{};
	Clock::time_point lastSend{};
	float             slowed{ 0.0F };  // the speed we set, 0 if none

	std::int32_t Setting(const char* a_name, std::int32_t a_default)
	{
		const auto shipped = REX::W32::GetPrivateProfileIntA("Radial", a_name, a_default, DEFAULTS_FILE);
		return static_cast<std::int32_t>(REX::W32::GetPrivateProfileIntA("Radial", a_name, static_cast<std::int32_t>(shipped), SETTINGS_FILE));
	}

	// The key of the game's favorites, which the player may have changed.
	std::int32_t FavoritesKey()
	{
		if (const auto controls = RE::ControlMap::GetSingleton()) {
			for (const auto name : { "Quickkeys", "Favorites" }) {
				const auto key = static_cast<std::int32_t>(controls->GetMappedKey(name, RE::INPUT_DEVICE::kKeyboard));
				if (key > 0 && key < 0xFF) {
					return key;
				}
			}
		}
		REX::WARN("radial menu: the key of the game's favorites wasn't found, using Q");
		return 'Q';
	}

	Wheel::Slice Chosen()
	{
		const std::scoped_lock lock{ mutex };
		return pointer.Chosen();
	}

	// The game's own slow time, which Jet and Bullet Time use too. If one of those is on, time is slow already and is
	// left alone. Hold the mutex.
	void Slow()
	{
		const auto vats = RE::VATS::GetSingleton();
		if (!vats) {
			return;
		}
		if (slowed != 0.0F && vats->magicTimeSlowdown != slowed) {
			slowed = 0.0F;
		}
		if (const float wanted = speed; slowed == 0.0F && wanted < 1.0F && vats->magicTimeSlowdown <= 0.0F && RE::BSTimer::QGlobalTimeMultiplierTarget() == 1.0F) {
			vats->SetMagicTimeSlowdown(wanted, wanted);
			slowed = wanted;
			REX::INFO("radial menu: time at {}", wanted);
		}
	}

	// Undoes only what is still ours. Hold the mutex.
	void Unslow()
	{
		const auto  vats = RE::VATS::GetSingleton();
		const float ours = std::exchange(slowed, 0.0F);
		if (!vats || ours == 0.0F || vats->magicTimeSlowdown != ours) {
			return;
		}
		if (RE::BSTimer::QGlobalTimeMultiplierTarget() == ours) {
			vats->SetMagicTimeSlowdown(0.0F, 1.0F);
			REX::INFO("radial menu: time back to normal");
		} else {
			// V.A.T.S. runs the clock now. The call above would set it back to full speed.
			vats->magicTimeSlowdown = 0.0F;
			vats->playerMagicTimeSlowdown = 1.0F;
		}
	}

	std::string State()
	{
		std::string rig{ "null" };
		if (rigState) {
			rigState([](void* a_context, const char* a_json) { *static_cast<std::string*>(a_context) = a_json; }, &rig);
		}
		const auto          player = RE::PlayerCharacter::GetSingleton();
		const auto          stimpak = RE::TESForm::GetFormByID<RE::AlchemyItem>(STIMPAK);
		const auto          color = panel.color();
		NightVisionAPI::State vision;
		const auto worn = readVision && readVision(&vision);
		GunLightsAPI::State lights;
		const bool          hasLights = readLights && readLights(&lights);
		return std::format("{{\"color\":[{},{},{}],{},\"stimpaks\":{},\"rig\":{},\"aidKeys\":{},"
						   "\"vision\":{},\"lights\":{}}}",
			color[0], color[1], color[2], panel.weapons(), player && stimpak ? player->GetInventoryObjectCount(stimpak) : 0, rig, aidKeys.load(),
			worn ? std::format("{{\"enabled\":{},\"key\":{}}}", vision.enabled, vision.key) : "null",
			hasLights ? std::format("{{\"hasLight\":{},\"light\":{},\"hasLaser\":{},\"laser\":{},\"lightKey\":{},\"laserKey\":{}}}",
							lights.hasLight, lights.light, lights.hasLaser, lights.laser, lights.lightKey, lights.laserKey) :
						"null");
	}

	bool PageIsUp()
	{
		return view && pageReady && panel.prisma->IsValid(view);
	}

	void Send()
	{
		if (!PageIsUp()) {
			return;
		}
		if (auto json = State(); json != sent) {
			sent = std::move(json);
			panel.prisma->InteropCall(view, "showRadial", sent.c_str());
		}
	}

	void SendChosen()
	{
		if (PageIsUp()) {
			panel.prisma->InteropCall(view, "showChosen", std::to_string(static_cast<std::int32_t>(Chosen())).c_str());
		}
	}

	void Open()
	{
		if (!open || !PageIsUp()) {
			return;
		}
		if (!panel.free() || panel.prisma->IsAnyPanelVisible(view)) {
			Radial::Cancel();
			return;
		}
		Send();
		SendChosen();
		panel.prisma->Show(view);
		REX::INFO("radial menu: opened");
	}

	void HidePage()
	{
		if (view && panel.prisma->IsValid(view)) {
			panel.prisma->Hide(view);
		}
	}

	void Choose(Wheel::Slice a_slice)
	{
		HidePage();
		REX::INFO("radial menu: closed on slice {}", static_cast<std::int32_t>(a_slice));
		if (a_slice == Wheel::kNone) {
			return;
		}
		if (a_slice == Wheel::kStimpak) {
			panel.use(STIMPAK);
		} else {
			panel.take(static_cast<std::size_t>(Wheel::SLOTS[a_slice]));
		}
	}

	void Close(bool a_choose)
	{
		if (!open.exchange(false)) {
			return;
		}
		auto slice = Wheel::kNone;
		{
			const std::scoped_lock lock{ mutex };
			slice = a_choose ? pointer.Chosen() : Wheel::kNone;
			Unslow();
		}
		GameThread::AddTask("radial menu closes", [slice] { Choose(slice); });
	}

	void UseAidKey(std::uint32_t a_index)
	{
		const auto form = a_index == 0 ? STIMPAK : rigAid ? rigAid(a_index - 1) : 0;
		if (form != 0) {
			panel.use(form);
		} else {
			RE::SendHUDMessage::ShowHUDMessage("That pouch is empty.", nullptr, true, false);
		}
	}

	class Handler : public RE::BSInputEventUser
	{
		static const RE::ButtonEvent* Key(const RE::InputEvent* a_event)
		{
			const auto button = a_event ? a_event->As<RE::ButtonEvent>() : nullptr;
			return button && button->device == RE::INPUT_DEVICE::kKeyboard && button->idCode != 0 ? button : nullptr;
		}

		static std::optional<std::uint32_t> AidKey(const RE::ButtonEvent& a_key)
		{
			const auto index = a_key.idCode - FIRST_AID_KEY;
			return aidKeys && index >= 0 && index < static_cast<std::int32_t>(rigAid ? AID_KEYS : 1) ? std::optional{ static_cast<std::uint32_t>(index) } : std::nullopt;
		}

		// The key of Select Fire, for the gun that is chosen. With none chosen, Select Fire takes it for the one in hand.
		static std::optional<std::size_t> ModeKey(const RE::ButtonEvent& a_key)
		{
			const auto slice = open ? Chosen() : Wheel::kNone;
			if (slice == Wheel::kNone || !readMode || !a_key.QJustPressed() || a_key.idCode != modeKey) {
				return std::nullopt;
			}
			return slice == Wheel::kPrimary1 || slice == Wheel::kPrimary2 || slice == Wheel::kSidearm ? std::optional{ static_cast<std::size_t>(Wheel::SLOTS[slice]) } : std::nullopt;
		}

		bool ShouldHandleEvent(const RE::InputEvent* a_event) override
		{
			const auto key = Key(a_event);
			if (!key) {
				return false;
			}
			if (key->idCode == wheelKey) {
				// Until the page is there, the key goes to the game's own favorites.
				return key->QJustPressed() ? pageReady && panel.allowed(*key) : taken;
			}
			return ModeKey(*key) || (AidKey(*key) && panel.allowed(*key));
		}

		void OnButtonEvent(const RE::ButtonEvent* a_event) override
		{
			if (a_event->idCode == wheelKey) {
				OnWheelKey(*a_event);
			} else if (const auto slot = ModeKey(*a_event)) {
				GameThread::AddTask("fire mode in the radial menu", [slot = *slot] {
					if (panel.nextMode(slot)) {
						Send();
					}
				});
			} else if (const auto index = AidKey(*a_event); index && a_event->QJustPressed()) {
				GameThread::AddTask("aid key", [index = *index] { UseAidKey(index); });
			}
			const_cast<RE::ButtonEvent*>(a_event)->handled = RE::InputEvent::HANDLED_RESULT::kStop;  // as the game does
		}

		static void OnWheelKey(const RE::ButtonEvent& a_event)
		{
			if (a_event.value == 0.0F) {
				taken = false;
				Close(true);
				return;
			}
			{
				const std::scoped_lock lock{ mutex };
				lastKey = Clock::now();
				if (a_event.QJustPressed()) {
					pointer.Reset();
				}
			}
			if (a_event.QJustPressed()) {
				taken = true;
				open = true;
				GameThread::AddTask("radial menu opens", Open);
			}
		}

	public:
		static inline std::atomic<std::int32_t> modeKey{ 0 };
	};

	// The mouse turns the pointer instead of the player.
	struct Look
	{
		static void Hook(RE::LookHandler* a_handler, const RE::MouseMoveEvent* a_event)
		{
			if (!open || !a_event) {
				original(a_handler, a_event);
				return;
			}
			bool changed = false;
			{
				const std::scoped_lock lock{ mutex };
				const auto             before = pointer.Chosen();
				pointer.Move(static_cast<float>(a_event->mouseInputX), static_cast<float>(a_event->mouseInputY));
				changed = pointer.Chosen() != before;
			}
			if (changed) {
				GameThread::AddTask("radial menu pointer", SendChosen);
			}
		}

		static inline REL::Relocation<decltype(&Hook)> original;
	};

	// A click while the menu is open fires nothing. A trigger that was held before goes on until it is let go.
	struct Attack
	{
		static bool Hook(RE::AttackBlockHandler* a_handler, const RE::InputEvent* a_event)
		{
			const auto button = a_event ? a_event->As<RE::ButtonEvent>() : nullptr;
			const bool primary = button && button->strUserEvent == "PrimaryAttack";
			if (!primary && !(button && button->strUserEvent == "SecondaryAttack")) {
				return original(a_handler, a_event);
			}
			bool& kept = held[primary ? 0 : 1];
			if (button->QJustPressed()) {
				kept = open;
			}
			const bool blocked = kept;
			if (button->value == 0.0F) {
				kept = false;
			}
			return !blocked && original(a_handler, a_event);
		}

		static inline REL::Relocation<decltype(&Hook)> original;
		static inline std::array<bool, 2>              held{};  // pressed while the menu was open, and not let go since
	};

	void OnPageReady(PrismaView a_view)
	{
		panel.prisma->RegisterConsoleCallback(a_view, [](PrismaView, PRISMA_UI_API::ConsoleMessageLevel, const char* a_message) {
			REX::INFO("radial page: {}", a_message ? a_message : "");
		});
		panel.prisma->BindGameThreadUIEvent(a_view, "gameModels", [](const char* a_text, void*) {
			if (a_text && PageIsUp()) {
				panel.prisma->InteropCall(view, "showModels", Models::Prepare(a_text).c_str());
			}
		}, nullptr);
		pageReady = true;
		REX::INFO("radial menu: page ready");
		GameThread::AddTask("radial menu first state", Send);
	}
}

namespace Radial
{
	void Start(const Panel& a_panel)
	{
		panel = a_panel;
		readLights = GunLightsAPI::Request();
		readVision = NightVisionAPI::Request();
		readMode = SelectFireAPI::RequestRead();
		rigState = RigAPI::RequestState();
		rigAid = RigAPI::RequestAidItem();
		REX::INFO("radial menu: Gun Lights {}, Select Fire {}, Rig {}, its pouches {}", readLights != nullptr, readMode != nullptr, rigState != nullptr, rigAid != nullptr);
		LoadSettings();

		REL::Relocation<std::uintptr_t> look{ RE::LookHandler::VTABLE[0] };
		Look::original = look.write_vfunc(6, Look::Hook);
		REL::Relocation<std::uintptr_t> attack{ RE::AttackBlockHandler::VTABLE[0] };
		Attack::original = attack.write_vfunc(1, Attack::Hook);
	}

	void LoadSettings()
	{
		const auto choice = Setting("iKey", 1);
		const auto key = choice >= 0 && choice < static_cast<std::int32_t>(KEYS.size()) ? KEYS[static_cast<std::size_t>(choice)] : 0;
		wheelKey = key == FAVORITES ? FavoritesKey() : key;
		speed = static_cast<float>(std::clamp(Setting("iSpeed", 20), 5, 100)) / 100.0F;
		aidKeys = Setting("bAidKeys", 1) != 0;
		REX::INFO("radial menu: key {}, speed {}, aid keys {}", wheelKey.load(), speed.load(), aidKeys.load());
	}

	void Load()
	{
		LoadSettings();  // the game's controls are surely there now
		static Handler handler;
		if (const auto controls = RE::MenuControls::GetSingleton()) {
			auto& handlers = controls->handlers;
			if (handlers.empty() || handlers.front() != &handler) {
				if (const auto old = std::ranges::find(handlers, &handler); old != handlers.end()) {
					handlers.erase(old);
				}
				RE::BSInputEventUser* const user = &handler;
				handlers.insert(handlers.begin(), user);
			}
		}
		SelectFireAPI::Mode mode;
		if (const auto any = RE::TESForm::GetFormByID<RE::TESObjectWEAP>(0x00004822); any && readMode && readMode(any, nullptr, &mode)) {
			Handler::modeKey = mode.key;
		}
		if (!view || !panel.prisma->IsValid(view)) {
			pageReady = false;
			sent.clear();
			view = panel.prisma->CreateView(PAGE, OnPageReady);
			if (!view) {
				REX::ERROR("PrismaUI could not load {}", PAGE);
				return;
			}
			panel.prisma->SetViewRole(view, PRISMA_UI_API::ViewRole::kWidget);
			panel.prisma->Hide(view);
		}
	}

	void Update()
	{
		using namespace std::chrono_literals;

		if (!open) {
			return;
		}
		bool lost = false, send = false;
		{
			const std::scoped_lock lock{ mutex };
			const auto             now = Clock::now();
			// The game repeats a held key every frame. If that stops, the player let go while another window had the keyboard.
			lost = now - lastKey > 1s;
			send = now - lastSend > 150ms;
			if (send) {
				lastSend = now;
			}
			if (!lost && open) {
				Slow();
			}
		}
		if (lost) {
			REX::INFO("radial menu: the key went quiet");
			Cancel();
		} else if (send) {
			GameThread::AddTask("radial menu state", Send);
		}
	}

	void Cancel()
	{
		Close(false);
	}

	void MenuOpened()
	{
		if (open) {
			GameThread::AddTask("radial menu, a menu opened", [] {
				if (const auto ui = RE::UI::GetSingleton(); ui && ui->GameIsPaused()) {
					Cancel();
				}
			});
		}
	}
}
