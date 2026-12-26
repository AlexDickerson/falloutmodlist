#include "Threads.h"

#include <atomic>
#include <chrono>
#include <cstdint>
#include <format>
#include <map>
#include <memory>
#include <mutex>
#include <thread>

namespace Threads
{
	namespace
	{
		using Clock = std::chrono::steady_clock;

		constexpr auto TASK_PAUSE = std::chrono::milliseconds(5);     // between two tasks, so they arrive at any point of a frame
		constexpr auto TASK_LENGTH = std::chrono::microseconds(200);  // about as long as a task with a little work
		constexpr auto LAST_TASKS = std::chrono::seconds(1);

		std::atomic<bool>          updating{ false };
		std::atomic<std::uint64_t> updates{ 0 };
		std::atomic<std::uint32_t> updateThread{ 0 };
		std::atomic<std::int64_t>  updateTime{ 0 };  // nanoseconds
		Clock::time_point          updateStart;      // only the player's update uses it

		struct Tally
		{
			std::mutex                         lock;
			std::map<std::uint32_t, unsigned> threads;
			unsigned                           ran{ 0 };
			unsigned                           overlapped{ 0 };
			unsigned                           inside{ 0 };  // called by the update itself, so not a race
		};

		void Task(Tally& a_tally)
		{
			const auto here = REX::W32::GetCurrentThreadId();
			const auto before = updates.load();
			const bool during = updating;
			const bool inside = during && here == updateThread;
			for (const auto end = Clock::now() + TASK_LENGTH; Clock::now() < end;) {
			}
			const bool overlapped = !inside && (during || updating || updates != before);

			const std::scoped_lock lock{ a_tally.lock };
			++a_tally.ran;
			++a_tally.threads[here];
			a_tally.overlapped += overlapped;
			a_tally.inside += inside;
		}
	}

	void UpdateBegins()
	{
		updateStart = Clock::now();
		updateThread = REX::W32::GetCurrentThreadId();
		++updates;
		updating = true;
	}

	void UpdateEnds()
	{
		updating = false;
		updateTime += std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now() - updateStart).count();
	}

	std::string Measure(double a_seconds)
	{
		// Shared with the tasks, because one can still run after this has returned.
		const auto tally = std::make_shared<Tally>();
		const auto start = Clock::now();
		const auto firstUpdate = updates.load();
		const auto firstTime = updateTime.load();

		unsigned sent = 0;
		while (std::chrono::duration<double>(Clock::now() - start).count() < a_seconds) {
			F4SE::GetTaskInterface()->AddTask([tally]() { Task(*tally); });
			++sent;
			std::this_thread::sleep_for(TASK_PAUSE);
		}
		const std::chrono::duration<double, std::nano> length = Clock::now() - start;
		const auto                                     share = static_cast<double>(updateTime - firstTime) / length.count();
		const auto                                     seen = updates - firstUpdate;
		std::this_thread::sleep_for(LAST_TASKS);

		const std::scoped_lock lock{ tally->lock };
		std::string            threads;
		for (const auto& [id, count] : tally->threads) {
			threads += std::format("{}\"{}\": {}", threads.empty() ? "" : ", ", id, count);
		}
		return std::format(
			"{{\"sent\": {}, \"ran\": {}, \"overlapped\": {}, \"inside\": {}, \"threads\": {{{}}}, "
			"\"updates\": {}, \"update_thread\": {}, \"update_share\": {:.4f}, \"main_loop_thread\": {}}}",
			sent, tally->ran, tally->overlapped, tally->inside, threads, seen, updateThread.load(), share,
			RE::Main::GetSingleton() ? RE::Main::GetSingleton()->threadID : 0);
	}
}
