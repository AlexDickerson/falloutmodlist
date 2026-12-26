#pragma once

// Logs on which thread our work really runs. This only measures and changes nothing.
//
// "Elsewhere" means on another thread than the game's main loop. That is normal: on 1.10.163 the player's update and
// F4SE's tasks both run on worker threads. Tasks don't overlap with the player's update
// (measured with Console Bridge's !threads), so work on it doesn't have to move.
//
// Lines in the log, all starting with "thread check:", come at 1, 10, 100, ... runs and the first time a piece of work
// runs elsewhere. They are no warnings, because tools/game-checks fails a round for those.

#include "ThreadTally.h"

#include <functional>
#include <string_view>
#include <utility>

namespace GameThread
{
	// The thread of the game's main loop, or 0 before there is one.
	inline std::uint32_t Id()
	{
		const auto main = RE::Main::GetSingleton();
		return main ? main->threadID : 0;
	}

	// Call it where the work runs.
	inline void Check(std::string_view a_work)
	{
		static auto& tally = *new ThreadTally;  // never freed: tasks can still run while the game closes
		const auto         game = Id();
		const auto         here = REX::W32::GetCurrentThreadId();
		if (const auto count = tally.Add(a_work, here != game)) {
			REX::INFO("thread check: {}: {} runs, {} elsewhere; now on {}, the game's is {}", a_work, count->runs, count->elsewhere, here, game);
		}
	}

	// In place of F4SE::GetTaskInterface()->AddTask. The name has to be a literal.
	inline void AddTask(const char* a_work, std::function<void()> a_task)
	{
		F4SE::GetTaskInterface()->AddTask([a_work, task = std::move(a_task)]() {
			Check(a_work);
			task();
		});
	}
}
