// The game zooms by taking degrees off the room's field of view, and takes the same number off the gun's, which is narrower.
// At a room of 110 and a gun of 80 degrees nothing is left above about 5.3x, and the gun is drawn upside down.
// Here the gun's view narrows by the same factor as the room's instead of by the same number of degrees.

#include "Fixes.h"
#include "Patch.h"
#include "Settings.h"

#include <numbers>

namespace
{
	float share{ 0.6f };  // how much of a scope's zoom the gun takes: 1 enlarges it as much as the room, 0 not at all

	// Sights below the first zoom take all of it, scopes from the second on take `share`. In between it changes
	// smoothly, so nothing jumps while the view zooms in or out.
	constexpr float SIGHT_ZOOM{ 1.5f };
	constexpr float SCOPE_ZOOM{ 4.0f };

	float Value(const RE::PlayerCamera* a_camera, std::ptrdiff_t a_offset)
	{
		return *reinterpret_cast<const float*>(reinterpret_cast<const std::uint8_t*>(a_camera) + a_offset);
	}

	float HalfTangent(float a_degrees)
	{
		return std::tan(a_degrees * std::numbers::pi_v<float> / 360.0f);
	}

	// Takes the place of the game's function for the field of view of the gun.
	float GunFieldOfView(const RE::PlayerCamera* a_camera)
	{
		const auto gun = Value(a_camera, 0x16C);
		if (*(reinterpret_cast<const std::uint8_t*>(a_camera) + 0x1A9) == 0) {
			return gun;
		}
		const auto room = Value(a_camera, 0x168);
		const auto zoom = Value(a_camera, 0x170);       // degrees, below 0 while zoomed in
		const auto animation = Value(a_camera, 0x17C);
		if (zoom >= 0.0f || room + zoom <= 0.0f || room <= 0.0f) {
			return gun + animation + zoom;
		}
		const auto narrowed = HalfTangent(room + zoom) / HalfTangent(room);  // one over the zoom
		const auto scope = std::clamp(std::log(1.0f / (narrowed * SIGHT_ZOOM)) / std::log(SCOPE_ZOOM / SIGHT_ZOOM), 0.0f, 1.0f);
		const auto factor = std::pow(narrowed, 1.0f + scope * (share - 1.0f));
		return std::atan(HalfTangent(gun) * factor) * 360.0f / std::numbers::pi_v<float> + animation;
	}
}

bool Fixes::ScopeZoom()
{
	const auto getter = REL::ID(50495).address();
	// The whole of the game's function, so that nothing else is replaced by mistake.
	if (!Patch::Matches(getter, { 0x80, 0xB9, 0xA9, 0x01, 0x00, 0x00, 0x00,
									0xF3, 0x0F, 0x10, 0x81, 0x6C, 0x01, 0x00, 0x00,
									0x74, 0x14,
									0xF3, 0x0F, 0x10, 0x89, 0x7C, 0x01, 0x00, 0x00,
									0xF3, 0x0F, 0x58, 0x89, 0x70, 0x01, 0x00, 0x00,
									0xF3, 0x0F, 0x58, 0xC1 })) {
		return false;
	}
	share = static_cast<float>(std::clamp(Settings::Read("View", "iZoomedGun", 60), 0, 100)) / 100.0f;
	REL::GetTrampoline().write_jmp<5>(getter, GunFieldOfView);
	return true;
}
