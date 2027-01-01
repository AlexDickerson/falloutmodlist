#pragma once

#include "AutoReload.h"
#include "CrankQueue.h"
#include "Icons.h"
#include "SlowReload.h"
#include "StuckReload.h"

#include <atomic>

// Shared by input, player update and HUD hooks. Hold the plugin mutex for non-atomic fields.
struct PendingReload
{
	StuckReload    reload;
	StuckReload    draw;
	CrankQueue     cranks;
	AutoReload     automatic;
	SlowReload     slow;
	Icons::Refusal refusal;
	float          refusalSeconds{ 0.0f };
	std::uint32_t  swap{ 0 };  // the ammo to change to before the reload, 0 for none
	float          swapSeconds{ 0.0f };  // how long that is still tried

	std::atomic_bool refused{ false };
	std::atomic_bool checked{ false };
	std::atomic_bool pressedDrawn{ false };
	std::atomic_bool pressedSheathed{ false };
	std::atomic_bool heldBack{ false };

	void Reset()
	{
		reload = {};
		draw = {};
		cranks = {};
		automatic = {};
		slow.Reset();
		refusal = {};
		refusalSeconds = 0.0f;
		swap = 0;
		swapSeconds = 0.0f;
		refused = checked = pressedDrawn = pressedSheathed = heldBack = false;
	}
};
