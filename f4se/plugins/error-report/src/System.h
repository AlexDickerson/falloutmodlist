#pragma once

// What only Windows and Direct3D can tell. No game types here, so that the Windows headers stay in System.cpp.

#include "Clean.h"

#include <chrono>
#include <cstdint>
#include <string>
#include <vector>

namespace System
{
	struct Picture
	{
		std::uint32_t             width{ 0 };
		std::uint32_t             height{ 0 };
		std::vector<std::uint8_t> pixels;  // blue, green, red
	};

	Clean::Names Names();

	// How long ago the game was started.
	std::chrono::seconds Running();

	// Windows, processor, memory and graphics card, a line each. The swap chain may be null.
	std::string Machine(void* a_swapChain);

	// Calls a_taken once, on the game's thread of drawing, with its next finished frame. The frame is empty if it can't be
	// read. False, without a call, if the frames can't be watched at all.
	bool TakeFrame(void* a_swapChain, void (*a_taken)(Picture));

	// Empty if Windows can't.
	std::vector<std::uint8_t> Jpeg(const Picture& a_picture);
}
