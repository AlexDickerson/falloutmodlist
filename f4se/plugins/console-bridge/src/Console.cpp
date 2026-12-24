#include "Console.h"

#include "Hook.h"

#include <atomic>
#include <chrono>
#include <cstdarg>
#include <cstdio>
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

		// Loading a save or a cell can hold the main thread for a while.
		constexpr auto START_TIMEOUT = 120s;
		constexpr auto RETRY_DELAY = 50ms;

		// The game queues a command and prints its output a moment after ExecuteCommand returns.
		// Collect until the console has been quiet for a while. Conditions the game evaluates in the
		// background print too and can keep it busy, so there is an upper limit.
		constexpr auto QUIET_TIME = 250ms;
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
			std::string        command;
			std::atomic<Phase> phase{ Phase::Waiting };
			std::promise<bool> finished;  // false if F4SE used a thread other than the main one
		};

		Capture       capture;
		std::uint32_t mainThread{ 0 };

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

		void RunOnMainThread(Job& a_job)
		{
			if (REX::W32::GetCurrentThreadId() != mainThread) {
				a_job.finished.set_value(false);
				return;
			}

			auto expected = Phase::Waiting;
			if (!a_job.phase.compare_exchange_strong(expected, Phase::Running)) {
				return;
			}

			{
				std::lock_guard guard(capture.lock);
				capture.output.clear();
				capture.lastPrint = Clock::now();
				capture.active = true;
			}
			RE::Console::ExecuteCommand(a_job.command.c_str());
			a_job.finished.set_value(true);
		}

		// Returns an empty string once the command has run, otherwise why it didn't.
		std::string RunAndWait(const std::string& a_command)
		{
			const auto deadline = Clock::now() + START_TIMEOUT;
			while (true) {
				const auto job = std::make_shared<Job>();
				job->command = a_command;
				auto finished = job->finished.get_future();
				F4SE::GetTaskInterface()->AddTask([job]() { RunOnMainThread(*job); });

				if (finished.wait_until(deadline) == std::future_status::timeout) {
					auto expected = Phase::Waiting;
					if (job->phase.compare_exchange_strong(expected, Phase::Cancelled)) {
						return "not run: the game did not process tasks in time (loading, paused or in the background?)";
					}
					// already running, so its result is still coming
				}
				if (finished.get()) {
					return {};
				}
				if (Clock::now() > deadline) {
					return "not run: F4SE never offered the main thread";
				}
				std::this_thread::sleep_for(RETRY_DELAY);
			}
		}

		std::string CollectOutput()
		{
			const auto limit = Clock::now() + MAX_OUTPUT_TIME;
			while (true) {
				std::this_thread::sleep_for(RETRY_DELAY);
				const auto      now = Clock::now();
				std::lock_guard guard(capture.lock);
				if (now >= limit || now - capture.lastPrint >= QUIET_TIME) {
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

	Mailbox::Result Run(const std::string& a_command)
	{
		Mailbox::Result result{ .command = a_command, .error = RunAndWait(a_command) };
		if (result.error.empty()) {
			result.output = CollectOutput();
		}
		return result;
	}
}
