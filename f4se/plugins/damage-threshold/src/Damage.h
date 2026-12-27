#pragma once

#include "DamageThresholdAPI.h"
#include "Settings.h"

#include <string>

namespace Damage
{
	// Tab-separated column names for the hit log.
	std::string LogHeader();

	// For DamageThresholdAPI.h.
	bool AddModifier(DamageThreshold::Modifier a_modifier);
	bool AddObserver(DamageThreshold::Observer a_observer);

	// Problems go to the plugin log. Hooks may stay in place after one, so the DLL must stay loaded.
	void Install(const Settings& a_settings);
}
