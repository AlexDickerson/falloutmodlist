// Single numbers of the game that small mods changed from a script or an INI.

#include "Fixes.h"

namespace Fixes
{
	// What "cl rim" writes. Lighting shaders read it on every draw, and no save or load changes it.
	bool RimLight()
	{
		// It already holds 0.02 at data ready in this list, from a source not found yet. So no check of the old value.
		static REL::Relocation<float*> rim{ REL::ID(1192770) };
		*rim = 0.02f;
		return true;
	}

	// Below zero, the workshop's highlight doesn't flash. The game reads the setting at each highlight.
	bool WorkshopHighlight()
	{
		const auto setting = RE::GetINISetting("fWorkshopShaderSolidBurstAmount:Workshop");
		if (!setting) {
			return false;
		}
		setting->SetFloat(-2.0f);
		return true;
	}
}
