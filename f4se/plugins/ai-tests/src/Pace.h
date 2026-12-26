#pragma once

#include <chrono>
#include <cstdint>
#include <optional>
#include <string>

// Runs tests faster than real time. Off, and nothing is hooked, unless IRONMAN_FIXED_STEP is set:
//   IRONMAN_FIXED_STEP=60  from the first test on, every frame counts as exactly 1/60 s, however long it really took.
//                          0: real time, but the paths are counted
//   IRONMAN_SPEED=n        at most n times as fast as real time. 0 or unset: as fast as the PC can. Needs the game's own
//                          frame cap off. Until the first test, at most 60 frames a second
//   IRONMAN_PATHS=n        with a fixed step, the pathfinding thread builds up to n paths in each frame, and each frame waits
//                          until it has. 0 or unset: the thread is left alone, and falls behind when frames are fast
namespace Pace
{
	// Call on the main thread while F4SE loads the plugins.
	void Load();

	// Call once the test cell has loaded. Works from the next frame on, and until the game closes, because the game's clock
	// is then ahead of the real one and can't go back.
	std::optional<std::string> StartFixedStep();
	bool                       FixedStep();

	// What the tests wait by: real time, or with a fixed step the time that has passed in the game's own frames.
	struct Clock
	{
		using duration = std::chrono::steady_clock::duration;
		using time_point = std::chrono::steady_clock::time_point;

		static time_point now();
	};

	struct Paths
	{
		std::uint32_t frames;
		std::uint32_t mostWaiting;  // requests in the queue at the end of a frame
		std::uint32_t pauses;       // how often the pathfinding thread paused with more to do
		double        pause;        // milliseconds each, on average
		double        held;         // milliseconds a frame waited for paths, on average
	};

	// Since the last call. Empty without the variables.
	std::optional<Paths> TakePaths();
}
