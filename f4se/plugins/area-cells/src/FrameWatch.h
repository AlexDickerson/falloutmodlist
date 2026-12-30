#pragma once

// Finds out what the game waits for when a frame takes long. While on, a thread of its own watches the frames. In a long
// one it stops each of the game's threads for a moment, copies its stack, and lets it go on. The stacks that turn up most
// go to the log, as return addresses in Fallout4.exe and other modules.
// Kept apart from the game headers because of Windows.h.
namespace FrameWatch
{
	// On the thread of the main loop, once a frame.
	void Frame();

	// Returns whether it watches now. The second call writes what was found.
	bool Toggle();

	std::string Status();
}
