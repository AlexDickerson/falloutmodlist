#include "Console.h"

#include "Hook.h"
#include "Threads.h"

#include <atomic>
#include "Quiet.h"

#include <chrono>
#include <cstdarg>
#include <cstdio>
#include <deque>
#include <functional>
#include <future>
#include <memory>
#include <mutex>
#include <thread>
#include <utility>

namespace Console
{
	namespace
	{
		using namespace std::chrono_literals;

		// Loading a save or a cell can take a while. Shorter than the 60 s that tools/game-slots waits for an answer.
		constexpr auto START_TIMEOUT = 50s;
		// The game can drop a task, so another one goes out after this long.
		constexpr auto TASK_LOST = 1s;
		constexpr auto RETRY_DELAY = 50ms;

		// The game queues a command and prints its output a moment after ExecuteCommand returns.
		// Collect until the console has been quiet for a while. Conditions the game evaluates in the
		// background print too and can keep it busy, so there is an upper limit.
		constexpr auto MAX_OUTPUT_TIME = 3s;

		using Clock = std::chrono::steady_clock;

		struct Capture
		{
			std::mutex        lock;
			bool              active{ false };
			Clock::time_point lastPrint;
			std::string       output;
		};

		enum class Phase
		{
			Waiting,
			Running,
			Cancelled
		};

		struct Job
		{
			std::function<void()> work;
			std::atomic<Phase>    phase{ Phase::Waiting };
			std::promise<void>    finished;
		};

		Capture       capture;
		std::uint32_t mainThread{ 0 };

		// Two ways lead to the game's thread, and whichever comes first takes the job. In the menus only F4SE's tasks run.
		// After a `coc` from the main menu no task gets through any more, but the player is updated every frame.
		std::mutex                       waitingLock;
		std::deque<std::shared_ptr<Job>> waiting;
		std::atomic_flag                 working;  // tasks and the player's update could meet on two threads
		std::atomic<std::uint32_t>       updateThread{ 0 };
		std::atomic<std::uint32_t>       tasksElsewhere{ 0 };

		void (*OriginalPrint)(RE::ConsoleLog*, const char*, std::va_list){ nullptr };
		void (*OriginalAddString)(RE::ConsoleLog*, const char*){ nullptr };

		// Print may call AddString, and the text must be recorded once.
		thread_local bool inPrint{ false };

		// Each call is one console message. Not all of them end with a line break.
		void Record(std::string_view a_text)
		{
			while (a_text.ends_with('\n') || a_text.ends_with('\r')) {
				a_text.remove_suffix(1);
			}

			std::lock_guard guard(capture.lock);
			if (capture.active) {
				capture.lastPrint = Clock::now();
				capture.output += a_text;
				capture.output += '\n';
			}
		}

		void PrintDetour(RE::ConsoleLog* a_log, const char* a_format, std::va_list a_args)
		{
			if (a_format) {
				std::va_list copy;
				va_copy(copy, a_args);
				const auto length = std::vsnprintf(nullptr, 0, a_format, copy);
				va_end(copy);
				if (length > 0) {
					std::string text(static_cast<std::size_t>(length), '\0');
					va_copy(copy, a_args);
					std::vsnprintf(text.data(), text.size() + 1, a_format, copy);
					va_end(copy);
					Record(text);
				}
			}

			const bool outer = std::exchange(inPrint, true);
			OriginalPrint(a_log, a_format, a_args);
			inPrint = outer;
		}

		void AddStringDetour(RE::ConsoleLog* a_log, const char* a_text)
		{
			if (a_text && !inPrint) {
				Record(a_text);
			}
			OriginalAddString(a_log, a_text);
		}

		void RunWaiting()
		{
			if (working.test_and_set()) {
				return;
			}
			std::shared_ptr<Job> job;
			{
				std::lock_guard guard(waitingLock);
				if (!waiting.empty()) {
					job = std::move(waiting.front());
					waiting.pop_front();
				}
			}
			auto expected = Phase::Waiting;
			if (job && job->phase.compare_exchange_strong(expected, Phase::Running)) {
				job->work();
				job->finished.set_value();
			}
			working.clear();
		}

		// F4SE sometimes runs tasks on a thread that isn't the game's.
		void OnTask()
		{
			const auto thread = REX::W32::GetCurrentThreadId();
			if (thread == mainThread || thread == updateThread) {
				RunWaiting();
			} else {
				++tasksElsewhere;
			}
		}

		struct PlayerUpdate
		{
			static void Hook(RE::PlayerCharacter* a_player, float a_delta)
			{
				Threads::UpdateBegins();
				original(a_player, a_delta);
				Threads::UpdateEnds();
				updateThread = REX::W32::GetCurrentThreadId();
				RunWaiting();
			}

			static inline REL::Relocation<decltype(&Hook)> original;
		};

		std::string CollectOutput(std::chrono::milliseconds a_quiet)
		{
			const auto limit = Clock::now() + MAX_OUTPUT_TIME;
			while (true) {
				std::this_thread::sleep_for(RETRY_DELAY);
				const auto      now = Clock::now();
				std::lock_guard guard(capture.lock);
				if (now >= limit || now - capture.lastPrint >= a_quiet) {
					capture.active = false;
					return std::move(capture.output);
				}
			}
		}
	}

	bool Install()
	{
		mainThread = REX::W32::GetCurrentThreadId();

		const auto hook = [](const char* a_name, REL::ID a_id, auto* a_detour, auto** a_original) {
			const auto error = Hook::Install(
				reinterpret_cast<void*>(a_id.address()),
				reinterpret_cast<void*>(a_detour),
				reinterpret_cast<void**>(a_original));
			if (error) {
				REX::ERROR("could not hook {}: {}", a_name, error);
			}
			return !error;
		};

		// 1.10.163 ids, matching ConsoleManager in the F4SE 0.6.23 source (0x1262EC0, 0x1262F50)
		return hook("ConsoleLog::Print", REL::ID(799546), PrintDetour, &OriginalPrint) &&
		       hook("ConsoleLog::AddString", REL::ID(764), AddStringDetour, &OriginalAddString);
	}

	void HookPlayer()
	{
		REL::Relocation<std::uintptr_t> vtable{ RE::PlayerCharacter::VTABLE[0] };
		PlayerUpdate::original = vtable.write_vfunc(0xCF, PlayerUpdate::Hook);
	}

	std::string OnMainThread(const std::function<void()>& a_work)
	{
		const auto job = std::make_shared<Job>();
		job->work = a_work;
		auto finished = job->finished.get_future();
		{
			std::lock_guard guard(waitingLock);
			waiting.push_back(job);
		}

		const auto    deadline = Clock::now() + START_TIMEOUT;
		std::uint32_t tasks = 0;
		const auto    elsewhere = tasksElsewhere.load();
		while (Clock::now() < deadline) {
			++tasks;
			F4SE::GetTaskInterface()->AddTask([]() { OnTask(); });
			if (finished.wait_for(TASK_LOST) == std::future_status::ready) {
				return {};
			}
		}
		auto expected = Phase::Waiting;
		if (job->phase.compare_exchange_strong(expected, Phase::Cancelled)) {
			{
				std::lock_guard guard(waitingLock);
				std::erase(waiting, job);
			}
			return std::format("not run: the game was loading, paused or stuck for {} s ({} tasks sent, {} came on other threads, player update {})",
				START_TIMEOUT.count(), tasks, tasksElsewhere - elsewhere, updateThread != 0 ? "seen before" : "never seen");
		}
		finished.wait();  // it started just now
		return {};
	}

	Mailbox::Result Run(const std::string& a_command)
	{
		Mailbox::Result result{ .command = a_command };
		result.error = OnMainThread([&]() {
			{
				std::lock_guard guard(capture.lock);
				capture.output.clear();
				capture.lastPrint = Clock::now();
				capture.active = true;
			}
			RE::Console::ExecuteCommand(a_command.c_str());
		});
		if (result.error.empty()) {
			result.output = CollectOutput(Quiet::For(a_command));
		}
		return result;
	}
}
