#pragma once

#include <cstdint>
#include <filesystem>
#include <optional>
#include <string>

// For several copies of the game at once, each playing its own plan. Off unless these environment variables are set:
//   IRONMAN_COPY=n        this is copy n: it may start next to other copies, uses the folder copy-n,
//                        and stays in the background without taking the focus or the mouse
//   IRONMAN_DRAW_EVERY=n  during a test, draw the world only in every nth frame; 0: never. Menus are always drawn
namespace Copies
{
	// The number in an environment variable, if it is set.
	std::optional<std::uint32_t> Variable(const char* a_name);

	// Call while F4SE loads the plugins. The game looks for another copy right after that.
	void Load();

	// Where this copy finds its plan and writes its trace.
	std::filesystem::path Folder(const std::filesystem::path& a_folder);

	// Call once there is a plan to play. Returns what is on, or nothing if no variable is set.
	std::optional<std::string> Start();

	// Whether the test is at a point where the world may go undrawn.
	void AllowSkipping(bool a_allow);

	struct Frames
	{
		std::uint32_t count;
		std::uint32_t drawn;
		double        worst;  // milliseconds between two frames
	};

	// The frames since the last call. Empty without the variables.
	std::optional<Frames> TakeFrames();
}
