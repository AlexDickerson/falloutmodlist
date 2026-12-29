#pragma once

// The game tells the water shader how many lights shine on the water only if there is at least one, and skips lights that
// are switched off. What it leaves out keeps whatever was in that memory before. Suspected cause of distant water that is
// burnt out to white after some journeys. Here the number is always written, and every light starts out dark.
namespace WaterLights
{
	bool Install();

	void Turn(bool a_on);  // off: counts, but changes nothing

	std::string Status();
}
