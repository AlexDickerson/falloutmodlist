// While aiming, the game turns at a speed that follows the room's field of view in degrees: at a room of 110 faster than
// from the hip with iron sights, and it knows nothing about what a scope's lens magnifies. Here the speed follows the
// magnification instead.

#include "AimSpeed.h"
#include "Fixes.h"
#include "Settings.h"

#include <REX/W32/KERNEL32.h>

namespace
{
	float share{ 1.0f };

	// From our build of True Through Scope: what the lens magnifies, 0 while none is drawn.
	using LensZoom = float (*)();
	LensZoom lensZoom{ nullptr };

	float GameSetting(std::uint64_t a_id)
	{
		return *reinterpret_cast<const float*>(REL::ID(a_id).address() + 0x8);
	}

	float Value(const RE::PlayerCamera* a_camera, std::ptrdiff_t a_offset)
	{
		return *reinterpret_cast<const float*>(reinterpret_cast<const std::uint8_t*>(a_camera) + a_offset);
	}

	bool IsAiming(RE::PlayerCharacter* a_player)
	{
		const auto state = a_player->AsActorState()->gunState;
		return state == RE::GUN_STATE::kSighted || state == RE::GUN_STATE::kFireSighted;
	}

	// The part of the player that turns mouse and stick input into turning. The offsets are from the disassembly.
	struct Look
	{
		static std::uintptr_t Hook(void* a_this, void* a_2, std::uint8_t* a_input, float a_4)
		{
			const auto player = RE::PlayerCharacter::GetSingleton();
			const auto camera = RE::PlayerCamera::GetSingleton();
			if (a_input && player && camera && share > 0.0f &&
				(IsAiming(player))) {
				static const REL::Relocation<float (*)(const RE::PlayerCamera*)> roomView{ REL::ID(1021253) };
				const auto view = roomView(camera);
				const auto base = GameSetting(553420);  // fDefaultFOV
				if (base > 0.0f) {
					const auto game = GameSetting(1423601) * view / base;  // fIronSightsFOVRotateMult
					const auto factor = AimSpeed::Factor(game, Value(camera, 0x168), view, lensZoom ? lensZoom() : 0.0f, share);
					*reinterpret_cast<float*>(a_input + 0x10) *= factor;
					*reinterpret_cast<float*>(a_input + 0x18) *= factor;
				}
			}
			return original(a_this, a_2, a_input, a_4);
		}

		static inline std::uintptr_t (*original)(void*, void*, std::uint8_t*, float){ nullptr };
	};

	void ReadShare()
	{
		share = static_cast<float>(std::clamp(Settings::Read("View", "iZoomSensitivity", 100), 0, 100)) / 100.0f;
	}

	// So that the slider works without a restart.
	class MenuSink : public RE::BSTEventSink<RE::MenuOpenCloseEvent>
	{
		RE::BSEventNotifyControl ProcessEvent(const RE::MenuOpenCloseEvent& a_event, RE::BSTEventSource<RE::MenuOpenCloseEvent>*) override
		{
			if (!a_event.opening && a_event.menuName == "PauseMenu"sv) {
				ReadShare();
			}
			return RE::BSEventNotifyControl::kContinue;
		}
	};
}

bool Fixes::ZoomSensitivity()
{
	REL::Relocation<std::uintptr_t> table{ RE::VTABLE::PlayerCharacter[23] };
	const auto slot = reinterpret_cast<const std::uintptr_t*>(table.address()) + 1;
	if (*slot != REL::ID(1197830).address()) {
		return false;
	}
	ReadShare();
	Look::original = reinterpret_cast<decltype(Look::original)>(table.write_vfunc(0x1, Look::Hook));
	return true;
}

// After every plugin has loaded.
bool Fixes::ZoomSensitivityScopes()
{
	static MenuSink sink;
	const auto      ui = RE::UI::GetSingleton();
	if (!Look::original || !ui) {
		return false;
	}
	ui->RegisterSink(&sink);
	if (const auto tts = REX::W32::GetModuleHandleA("TrueThroughScope.dll")) {
		lensZoom = reinterpret_cast<LensZoom>(REX::W32::GetProcAddress(tts, "TTS_LensZoom"));
		if (!lensZoom) {
			REX::WARN("this True Through Scope doesn't tell its zoom, so its lenses don't slow the turning");
		}
	}
	return true;
}
