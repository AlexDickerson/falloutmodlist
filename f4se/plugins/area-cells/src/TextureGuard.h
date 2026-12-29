#pragma once

// A thread that loads a texture hands its data to the thread that talks to the graphics driver, and waits until that one
// is done. The data lives on the loading thread's stack and in a buffer that is freed afterwards. Sometimes, mostly with
// many cells loaded at once, the wait ends too early. The thread goes on with its next texture, and the older request then
// reads the newer one's data: too little of it crashes the driver, enough of it gives a wrong picture.
// Here the loading thread waits until its own request is really done.
namespace TextureGuard
{
	bool Install();

	std::string Status();
}
