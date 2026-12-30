// Fixes to what the player sees: camera, menus and fog.

#include "EngineCalculations.h"
#include "Fixes.h"
#include "Hook.h"
#include "Patch.h"
#include "Settings.h"
#include "ViewRules.h"

namespace
{
	bool IsReloading()
	{
		const auto player = RE::PlayerCharacter::GetSingleton();
		return player && player->AsActorState()->gunState == RE::GUN_STATE::kReloading;
	}

	// The two camera states take the keys for changing the view. They note that the key is down and act when it comes up.
	// Offsets are from the disassembly.
	void LogStay()
	{
		REX::INFO("the view stays, because the gun is being reloaded");
	}

	ViewRules::Provider prone{ nullptr };
	std::atomic_bool    ready{ false };
	bool                reloadEnabled{ false };

	ViewRules::Locks Locks()
	{
		return { reloadEnabled && IsReloading(), ViewRules::Locked(prone) };
	}

	struct FirstPerson
	{
		static void Hook(RE::TESCameraState* a_state, RE::ButtonEvent* a_event)
		{
			if (a_event && a_event->strUserEvent == "TogglePOV"sv) {
				const auto locks = Locks();
				if (toggle.Block(locks.BlockThirdPerson(), a_event->QJustPressed(), a_event->QPressed())) {
					*(reinterpret_cast<bool*>(a_state) + 0x83) = false;
					if (locks.reload && !a_event->QPressed()) {
						LogStay();
					}
					a_event->handled = RE::InputEvent::HANDLED_RESULT::kStop;
					return;
				}
			} else if (a_event && a_event->strUserEvent == "ZoomOut"sv && Locks().BlockThirdPerson()) {
				return;
			}
			original(a_state, a_event);
		}

		static inline ViewRules::Toggle toggle;
		static inline void (*original)(RE::TESCameraState*, RE::ButtonEvent*){ nullptr };
	};

	bool InstallFirstPerson()
	{
		REL::Relocation<std::uintptr_t> first{ RE::VTABLE::FirstPersonState[0] };
		if (!FirstPerson::original) {
			FirstPerson::original = reinterpret_cast<decltype(FirstPerson::original)>(first.write_vfunc(0x8, FirstPerson::Hook));
		}
		return FirstPerson::original && *reinterpret_cast<decltype(FirstPerson::original)*>(first.address() + 8 * sizeof(void*)) == FirstPerson::Hook;
	}

	struct AutoVanity
	{
		static void Enter(RE::PlayerCamera* a_camera)
		{
			if (!ViewRules::Locked(prone)) {
				original(a_camera);
			}
		}

		static inline void (*original)(RE::PlayerCamera*){ nullptr };
	};

	struct ThirdPerson
	{
		static void Hook(RE::ThirdPersonState* a_state, RE::ButtonEvent* a_event)
		{
			if (a_event && Locks().BlockFirstPerson()) {
				if (a_event->strUserEvent == "TogglePOV"sv) {
					if (!a_event->QPressed()) {
						// Holding the key turns the camera around the player. The game turns it back like this.
						if (std::exchange(a_state->togglePOVPressRegistered, false) && !a_state->freeRotationEnabled) {
							a_state->freeRotation = {};
						}
						LogStay();
					}
					return;
				}
				// Zooming in from the nearest point goes to first person.
				static const REL::Relocation<float*> nearest{ REL::ID(1011622) };  // fMinCurrentZoom
				if (a_event->strUserEvent == "ZoomIn"sv && a_state->currentZoomOffset <= *nearest) {
					return;
				}
			}
			original(a_state, a_event);
		}

		static inline void (*original)(RE::ThirdPersonState*, RE::ButtonEvent*){ nullptr };
	};

	// FallUI shows a fixed number as the most a companion can carry. This writes the real one over it whenever FallUI has
	// written its own.
	struct CarryWeight
	{
		using Value = Scaleform::GFx::Value;

		static void Hook(RE::ContainerMenu* a_menu, float a_delta, std::uint64_t a_time)
		{
			original(a_menu, a_delta, a_time);

			constexpr std::uint32_t PICKPOCKET{ 2 };
			constexpr std::uint32_t COMPANION{ 3 };
			const auto              mode = a_menu->menuMode.underlying();
			if (mode != PICKPOCKET && mode != COMPANION) {
				return;
			}
			const auto ref = a_menu->containerRef.get();
			const auto actor = ref ? ref->As<RE::Actor>() : nullptr;
			if (actor && a_menu->uiMovie) {
				Write(*a_menu->uiMovie, std::to_string(std::lround(actor->GetMaxCarryWeight())));
			}
		}

		static void Write(Scaleform::GFx::Movie& a_movie, const std::string& a_most)
		{
			Value list, holder, field, text, html;
			if (!a_movie.GetVariable(&list, "root1.FilterHolder_mc.Menu_mc.ContainerInventory_mc") || !list.IsObject() ||
				!list.Invoke("getChildByName", &holder, std::array<Value, 1>{ "FallUI_containerWeightHolder" }) || !holder.IsObject() ||
				!holder.Invoke("getChildAt", &field, std::array<Value, 1>{ 0 }) || !field.IsObject() ||
				!field.GetMember("text", &text) || !text.IsString()) {
				return;
			}

			const std::string_view shown{ text.GetString() };
			const auto number = EngineCalculations::Weight(shown);
			if (number.empty() || number == a_most || !field.GetMember("htmlText", &html) || !html.IsString()) {
				return;
			}

			// Its last place in front of a tag, so that the formatting stays.
			std::string page{ html.GetString() };
			if (!EngineCalculations::ReplaceWeight(page, number, a_most)) {
				return;
			}
			if (field.SetMember("htmlText", page.c_str()) && !std::exchange(logged, true)) {
				REX::INFO("the most a companion can carry is {} here, not {}", a_most, number);
			}
		}

		static inline bool logged{ false };
		static inline void (*original)(RE::ContainerMenu*, float, std::uint64_t){ nullptr };
	};

	// How strong the glow in the power armor and robot workbenches is. Below zero, only the outline is left. VATS and others use
	// the same number, and not all of them set it, so it goes back when the menu closes.
	class OutlineSink : public RE::BSTEventSink<RE::MenuOpenCloseEvent>
	{
		RE::BSEventNotifyControl ProcessEvent(const RE::MenuOpenCloseEvent& a_event, RE::BSTEventSource<RE::MenuOpenCloseEvent>*) override
		{
			if (a_event.menuName == "PowerArmorModMenu"sv || a_event.menuName == "RobotModMenu"sv) {
				const auto strength = reinterpret_cast<float*>(REL::ID(1065810).address());
				if (!a_event.opening) {
					if (std::exchange(_open, false)) {
						*strength = _before;
					}
				} else if (!std::exchange(_open, true)) {
					_before = std::exchange(*strength, -2.0f);
				}
			}
			return RE::BSEventNotifyControl::kContinue;
		}

		bool  _open{ false };
		float _before{ 0.0f };
	};

	// The game sets the field of view of the gun, the arms and the Pip-Boy to the same number as the room's when it makes or
	// resets the camera, and a save brings the number it was made with. Nothing else changes it in play.
	struct GunCamera
	{
		static void Set(RE::PlayerCamera* a_camera)
		{
			if (a_camera && degrees > 0.0f) {
				a_camera->firstPersonFOV = degrees;
			}
		}

		static RE::PlayerCamera* Make(std::uint64_t a_1, std::uint64_t a_2, std::uint64_t a_3, std::uint64_t a_4)
		{
			const auto camera = make(a_1, a_2, a_3, a_4);
			Set(camera);
			return camera;
		}

		// On the way to the main menu and before every load. A new game keeps this camera.
		static std::uint64_t Reset(std::uint64_t a_1, std::uint64_t a_2, std::uint64_t a_3, std::uint64_t a_4)
		{
			const auto result = reset(a_1, a_2, a_3, a_4);
			Set(RE::PlayerCamera::GetSingleton());
			return result;
		}

		static inline float degrees{ 0.0f };
		static inline RE::PlayerCamera* (*make)(std::uint64_t, std::uint64_t, std::uint64_t, std::uint64_t){ nullptr };
		static inline std::uint64_t (*reset)(std::uint64_t, std::uint64_t, std::uint64_t, std::uint64_t){ nullptr };
	};
}

extern "C" __declspec(dllexport) bool EngineFixes_ProneViewReady()
{
	return ready.load();
}

void Fixes::ProneView()
{
	const auto module = REX::W32::GetModuleHandleA("Prone.dll");
	if (!module) {
		return;
	}
	const auto provider = reinterpret_cast<ViewRules::Provider>(REX::W32::GetProcAddress(module, "Prone_BlocksThirdPerson"));
	if (!provider || !InstallFirstPerson()) {
		REX::ERROR("prone view unavailable: missing provider or first-person handler");
		return;
	}

	// UNVERIFIED: both idle paths call this function, which selects camera state 1.
	const auto enter = REL::ID(853233).address();  // 1.10.163 RVA 0x124E6D0
	if (!Patch::Matches(enter, { 0x40, 0x53, 0x48, 0x83, 0xEC, 0x20, 0x48, 0x8B, 0x41, 0x28 }) ||
		Hook::Install(reinterpret_cast<void*>(enter), reinterpret_cast<void*>(&AutoVanity::Enter), reinterpret_cast<void**>(&AutoVanity::original))) {
		REX::ERROR("prone view unavailable: cannot guard the idle camera");
		return;
	}
	prone = provider;
	ready.store(true);
	REX::INFO("prone view ready");
}

bool Fixes::ReloadAndView()
{
	// The game starts a reload again if the view changed during it.
	if (!Patch::Replace(REL::ID(601228).address() + 0x446,
			{ 0x40, 0x0F, 0x94, 0xC7 },     // sete dil
			{ 0x40, 0x32, 0xFF, 0x90 })) {  // xor dil, dil
		return false;
	}
	reloadEnabled = InstallFirstPerson();
	REL::Relocation<std::uintptr_t> third{ RE::VTABLE::ThirdPersonState[0] };
	ThirdPerson::original = reinterpret_cast<decltype(ThirdPerson::original)>(third.write_vfunc(0x8, ThirdPerson::Hook));
	return reloadEnabled;
}

bool Fixes::CompanionCarryWeight()
{
	REL::Relocation<std::uintptr_t> menu{ RE::VTABLE::ContainerMenu[0] };
	CarryWeight::original = reinterpret_cast<decltype(CarryWeight::original)>(menu.write_vfunc(0x4, CarryWeight::Hook));
	return true;
}

bool Fixes::OutlineHighlight()
{
	static OutlineSink sink;
	const auto         ui = RE::UI::GetSingleton();
	if (ui) {
		ui->RegisterSink(&sink);
	}
	return ui != nullptr;
}

// Every cell and lighting template that is loaded by now, those of mods included.
bool Fixes::InteriorFog()
{
	const auto data = RE::TESDataHandler::GetSingleton();
	if (!data) {
		return false;
	}

	const auto clear = [](RE::INTERIOR_DATA& a_light) {
		a_light.fogNear = 0.0f;
		a_light.fogFar = -1.0f;
	};
	std::size_t cells = 0;
	std::size_t templates = 0;
	for (const auto cell : data->interiorCells) {
		if (cell && cell->IsInterior() && cell->cellData.interior) {
			clear(*cell->cellData.interior);
			++cells;
		}
	}
	for (const auto light : data->GetFormArray<RE::BGSLightingTemplate>()) {
		if (light) {
			clear(light->data);
			++templates;
		}
	}
	REX::INFO("no fog in {} interiors and {} lighting templates", cells, templates);
	return cells > 0 && templates > 0;
}

bool Fixes::GunView()
{
	const auto make = REL::ID(129780).address() + 0xC8B;
	const auto reset = REL::ID(646339).address() + 0x772;
	if (!Patch::Matches(make, { 0xE8 }) || !Patch::Matches(reset, { 0xE8 }) ||
		!Patch::Call(make, GunCamera::Make, GunCamera::make) || !Patch::Call(reset, GunCamera::Reset, GunCamera::reset)) {
		return false;
	}
	GunCamera::degrees = static_cast<float>(std::clamp(Settings::Read("View", "iGun", 80), 40, 120));
	return true;
}

void Fixes::SetGunView()
{
	const auto camera = RE::PlayerCamera::GetSingleton();
	if (camera && GunCamera::degrees > 0.0f && camera->firstPersonFOV != GunCamera::degrees) {
		REX::INFO("field of view of the gun: {} after the load, now {}", camera->firstPersonFOV, GunCamera::degrees);
		GunCamera::Set(camera);
	}
}
