#pragma once

// Finds out what the game does and waits for in its frames. While on, a thread of its own stops each of the game's
// threads for a moment every 8 ms, copies its stack, and lets it go on. The log then shows, as a tree of return addresses
// in Fallout4.exe, how often each call was under way: while the main thread runs / waits for the frame's jobs / waits for
// the preparation of drawing.
// Kept apart from the game headers because of Windows.h.
namespace FrameWatch
{
	// On the thread of the main loop, once a frame.
	void Frame();

	// Returns whether it watches now. The second call writes what was found.
	bool Toggle();

	std::string Status();
}
