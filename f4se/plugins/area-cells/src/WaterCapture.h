#pragma once

// For finding faults in how water looks: on request, writes to the log what the graphics card is given for each piece of
// water drawn in the next moment. Compare a frame where the water is wrong with one where it is right.
namespace WaterCapture
{
	void Install();

	std::uint32_t Start();  // returns the number of the capture, which every line in the log carries
}
