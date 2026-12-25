#pragma once

#include "Mailbox.h"

#include <functional>
#include <string>

namespace Console
{
	// Call from F4SEPlugin_Load, which runs on the game's main thread.
	bool Install();

	// Call once the game's data is loaded, before the first command.
	void HookPlayer();

	// Runs a_work on the main thread and waits for it. Returns why it didn't run, or nothing. Call from any other thread.
	std::string OnMainThread(const std::function<void()>& a_work);

	// Runs a_command on the main thread and waits for it. Call from any other thread.
	Mailbox::Result Run(const std::string& a_command);
}
