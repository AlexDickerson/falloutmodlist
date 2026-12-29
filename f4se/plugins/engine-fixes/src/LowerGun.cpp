// A drawn gun that nothing is done with for a few seconds is lowered, in first person and out of combat.

#include "Fixes.h"

namespace
{
	constexpr float DELAY = 3.0f;  // seconds

	// The engine's own request for a gun state: kBlocked lowers the gun, kDrawn raises a lowered one.
	bool Request(RE::Actor* a_actor, RE::GUN_STATE a_state)
	{
		static REL::Relocation<bool (*)(RE::Actor*, RE::GUN_STATE)> request{ REL::ID(777817) };
		return request(a_actor, a_state);
	}

	void Tick(RE::PlayerCharacter& a_player, float a_delta)
	{
		static float left = DELAY;
		static bool  lowered = false;  // by us: the game also lowers a gun that is blocked by a wall

		const auto state = a_player.gunState;
		if (lowered && state != RE::GUN_STATE::kBlocked) {
			lowered = false;  // the player raised it by aiming, firing or the like
			left = DELAY;
		}

		const auto camera = RE::PlayerCamera::GetSingleton();
		const bool firstPerson = camera && camera->currentState && camera->currentState->id.get() == RE::CameraState::kFirstPerson;
		const bool inCombat = a_player.IsInCombat();
		const bool idle = state == RE::GUN_STATE::kDrawn || state == RE::GUN_STATE::kRelaxed || state == RE::GUN_STATE::kAlert;
		const bool sprinting = (a_player.moveMode & 0x100) != 0;

		if (inCombat && lowered) {
			Request(&a_player, RE::GUN_STATE::kDrawn);
			lowered = false;
		}
		if (!firstPerson || inCombat || !idle || sprinting || a_player.meleeAttackState != 0 ||
			a_player.weaponState != RE::WEAPON_STATE::kDrawn) {
			left = DELAY;
			return;
		}
		if ((left -= a_delta) <= 0.0f) {
			lowered = Request(&a_player, RE::GUN_STATE::kBlocked);
			left = DELAY;
		}
	}

	// Runs on the main thread each frame the game isn't paused.
	struct PlayerUpdate
	{
		static void Hook(RE::PlayerCharacter* a_player, float a_delta)
		{
			original(a_player, a_delta);
			Tick(*a_player, a_delta);
		}

		static inline REL::Relocation<decltype(&Hook)> original;
	};
}

namespace Fixes
{
	bool LowerGun()
	{
		REL::Relocation<std::uintptr_t> vtable{ RE::PlayerCharacter::VTABLE[0] };
		PlayerUpdate::original = vtable.write_vfunc(0xCF, PlayerUpdate::Hook);
		return true;
	}
}
