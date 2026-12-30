// A drawn gun that nothing is done with for a few seconds is lowered, in first person and out of combat.

#include "EngineCalculations.h"
#include "Fixes.h"
#include "Patch.h"

namespace
{
	constexpr float DELAY = 3.0f;   // seconds
	constexpr float ANSWER = 0.5f;  // seconds for the animation to say that the gun is down

	bool holding = false;  // we asked the gun down, and the game mustn't raise it

	// The engine's own request for a gun state: kBlocked lowers the gun, kDrawn raises a lowered one.
	bool Request(RE::Actor* a_actor, RE::GUN_STATE a_state)
	{
		static REL::Relocation<bool (*)(RE::Actor*, RE::GUN_STATE)> request{ REL::ID(777817) };
		return request(a_actor, a_state);
	}

	void Tick(RE::PlayerCharacter& a_player, float a_delta)
	{
		static float left = DELAY;
		static float held = 0.0f;
		static bool  down = false;  // the state has reached kBlocked while we held

		// The animation graph sets the state some frames after a request.
		const auto state = a_player.gunState;
		const auto camera = RE::PlayerCamera::GetSingleton();
		const bool firstPerson = camera && camera->currentState && camera->currentState->id.get() == RE::CameraState::kFirstPerson;
		const bool inCombat = a_player.IsInCombat();
		const bool idle = state == RE::GUN_STATE::kDrawn || state == RE::GUN_STATE::kRelaxed || state == RE::GUN_STATE::kAlert;
		const bool allowed = firstPerson && !inCombat && (a_player.moveMode & 0x100) == 0 /* sprinting */ &&
		                     a_player.meleeAttackState == 0 && a_player.weaponState == RE::WEAPON_STATE::kDrawn;

		if (holding) {
			held += a_delta;
			down = down || state == RE::GUN_STATE::kBlocked;
			// Aiming, firing, reloading and throwing end it, and so does anything that raised the gun.
			const bool busy = !idle && state != RE::GUN_STATE::kBlocked;
			if (!allowed || busy || (down ? state != RE::GUN_STATE::kBlocked : held > ANSWER)) {
				holding = false;
				if (inCombat) {
					Request(&a_player, RE::GUN_STATE::kDrawn);
				}
			}
			left = DELAY;
			return;
		}
		if (EngineCalculations::Lower(left, a_delta, allowed, idle, DELAY)) {
			holding = Request(&a_player, RE::GUN_STATE::kBlocked);
			held = 0.0f;
			down = false;
			left = DELAY;
		}
	}

	// Ten times a second the game lowers the player's gun at a wall or in a talk, and raises it otherwise.
	struct CoverCheck
	{
		static void Hook(RE::PlayerCharacter* a_player, float a_delta)
		{
			if (!holding) {
				original(a_player, a_delta);
			}
		}

		static inline void (*original)(RE::PlayerCharacter*, float){ nullptr };
	};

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
		if (!Patch::Call(REL::ID(283572).address() + 0x3D, CoverCheck::Hook, CoverCheck::original)) {
			return false;
		}
		REL::Relocation<std::uintptr_t> vtable{ RE::PlayerCharacter::VTABLE[0] };
		PlayerUpdate::original = vtable.write_vfunc(0xCF, PlayerUpdate::Hook);
		return true;
	}
}
