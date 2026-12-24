#pragma once

#include "Mailbox.h"

namespace Console
{
	// Call from F4SEPlugin_Load, which runs on the game's main thread.
	bool Install();

	// Runs a_command on the main thread and waits for it. Call from any other thread.
	Mailbox::Result Run(const std::string& a_command);
}
