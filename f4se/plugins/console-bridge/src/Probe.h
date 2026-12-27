#pragma once

#include "Mailbox.h"

#include <filesystem>

// Requests that the game's console can't do, for tests. They start with "!", which no console command does.
namespace Probe
{
	bool IsProbe(const std::string& a_command);

	// Only asks, so it may run while someone else's test is going on.
	bool IsQuestion(const std::string& a_command);

	// Call from any thread but the main one. Pictures go into the folder.
	Mailbox::Result Run(const std::string& a_command, const std::filesystem::path& a_pictures);
}
