#pragma once

#include <NextMagazineAPI.h>

// Resolve at game data ready. Both requests return null before Magazines 0.9.0.
// The callback runs synchronously during input. Read immutable data only, take no locks,
// and return true only for a tube that Shell Reload will handle. Capacity excludes the chamber.
namespace ChamberAPI
{
	using Enabled = bool (*)();
	using Tube = bool (*)(std::uint32_t a_weapon, std::uint32_t a_capacity);
	using RegisterTube = void (*)(Tube);

	inline Enabled RequestEnabled() { return NextMagazine::Request<Enabled>("Magazines_ChamberEnabled"); }
	inline RegisterTube RequestRegisterTube() { return NextMagazine::Request<RegisterTube>("Magazines_RegisterTube"); }
}
