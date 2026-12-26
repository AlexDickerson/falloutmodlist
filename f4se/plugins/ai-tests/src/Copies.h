#pragma once

#include <chrono>
#include <cstdint>
#include <filesystem>
#include <optional>
#include <string>

// For several copies of the game at once, each playing its own plan. Off unless these environment variables are set:
//   IRONMAN_COPY=n        this is copy n: it may start next to other copies, uses the folder copy-n,
//                        and stays in the background without taking the focus or the mouse
//   IRONMAN_DRAW_EVERY=n  during a test, draw the world only in every nth frame; 0: never. Menus are always drawn
//   IRONMAN_FIXED_STEP=n  from the first test on, every frame counts as exactly 1/n s, however long it really took.
//                        With the frame cap off, tests then run as fast as the PC can. 0 or unset: real time
namespace Copies
{
	// Call while F4SE loads the plugins. The game looks for another copy right after that.
	void Load();

	// Where this copy finds its plan and writes its trace.
	std::filesystem::path Folder(const std::filesystem::path& a_folder);

	// Call once there is a plan to play. Returns what is on, or nothing if no variable is set.
	std::optional<std::string> Start();

	// Whether the test is at a point where the world may go undrawn.
	void AllowSkipping(bool a_allow);

	// Call on the main thread once the test cell has loaded. Stays on until the game closes, because the game's clock is
	// then ahead of the real one and can't go back.
	std::optional<std::string> StartFixedStep();
	bool                       FixedStep();

	// What the tests wait by: real time, or with a fixed step the time that has passed in the game's own frames.
	struct Clock
	{
		using duration = std::chrono::steady_clock::duration;
		using time_point = std::chrono::steady_clock::time_point;

		static time_point now();
	};

	struct Frames
	{
		std::uint32_t count;
		std::uint32_t drawn;
		double        worst;  // milliseconds between two frames
	};

	// The frames since the last call. Empty without the variables.
	std::optional<Frames> TakeFrames();
}
