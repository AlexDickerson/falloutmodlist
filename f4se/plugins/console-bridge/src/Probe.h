#pragma once

#include "Mailbox.h"

// Requests that the game's console can't do, for tests. They start with "!", which no console command does.
namespace Probe
{
	bool IsProbe(const std::string& a_command);

	// Call from any thread but the main one.
	Mailbox::Result Run(const std::string& a_command);
}
