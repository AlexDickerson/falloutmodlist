#include <algorithm>
#include <array>
#include <atomic>
#include <chrono>
#include <cstdint>
#include <cstring>
#include <format>
#include <functional>
#include <map>
#include <memory>
#include <set>
#include <string>
#include <thread>
#include <utility>
#include <vector>

#ifndef NOMINMAX
#	define NOMINMAX
#endif
#include <Windows.h>
#include <Psapi.h>
#include <TlHelp32.h>
#include <winternl.h>

#undef min
#undef max

#include "FrameWatch.h"

namespace FrameLog
{
	void Write(const std::string& a_line);  // in main.cpp, where the log is
}

namespace
{
	using namespace std::chrono_literals;
	using Clock = std::chrono::steady_clock;

	constexpr auto        LONG_FRAME{ 20ms };
	constexpr auto        BETWEEN_SAMPLES{ 15ms };
	constexpr std::size_t STACK{ 16 * 1024 };
	constexpr std::size_t DEPTH{ 14 };
	constexpr std::size_t MOST_LINES{ 25 };
	constexpr std::size_t MOST_CALLS{ 80 };
	constexpr auto        LOADING{ 5s };
	constexpr std::uint64_t WAITS_FOR_JOBS{ 0xD39560 };  // 1.10.163: Main::OnIdle, behind the wait for the frame's jobs (#790315)

	std::atomic<std::int64_t>  lastFrame{ 0 };
	std::atomic<std::uint32_t> mainThread{ 0 };
	std::atomic_bool           watching{ false };
	std::atomic_uint32_t       frames{ 0 };
	std::atomic_uint32_t       longFrames{ 0 };
	std::atomic_uint32_t       samples{ 0 };
	// Counted where the frame ends, not by the watcher, which can be late itself: frames by length in ms.
	std::array<std::atomic_uint32_t, 1001> lengths{};
	std::thread*               watcher{ nullptr };  // never destroyed: the game may close while it watches

	struct Thread
	{
		DWORD         id;
		HANDLE        handle;
		std::uint64_t stackEnd;
	};

	struct Module
	{
		std::uint64_t start;
		std::uint64_t end;
		std::string   name;
	};

	struct Snapshot
	{
		std::size_t                               size{ 0 };
		std::uint64_t                             rip{ 0 };
		std::array<std::uint64_t, STACK / 8>      stack{};
	};

	std::int64_t Now() { return Clock::now().time_since_epoch().count(); }

	std::vector<Module> Modules()
	{
		std::vector<HMODULE> handles(1024);
		DWORD                bytes = 0;
		std::vector<Module>  modules;
		if (!EnumProcessModules(GetCurrentProcess(), handles.data(), static_cast<DWORD>(handles.size() * sizeof(HMODULE)), &bytes)) {
			return modules;
		}
		handles.resize(std::min<std::size_t>(handles.size(), bytes / sizeof(HMODULE)));
		for (const auto handle : handles) {
			MODULEINFO info{};
			char       name[MAX_PATH]{};
			GetModuleInformation(GetCurrentProcess(), handle, &info, sizeof(info));
			GetModuleBaseNameA(GetCurrentProcess(), handle, name, MAX_PATH);
			const auto start = reinterpret_cast<std::uint64_t>(info.lpBaseOfDll);
			modules.push_back({ start, start + info.SizeOfImage, name });
		}
		std::ranges::sort(modules, {}, &Module::start);
		return modules;
	}

	const Module* Find(const std::vector<Module>& a_modules, std::uint64_t a_address)
	{
		const auto after = std::ranges::upper_bound(a_modules, a_address, {}, &Module::start);
		return after != a_modules.begin() && a_address < std::prev(after)->end ? &*std::prev(after) : nullptr;
	}

	std::vector<Thread> Threads()
	{
		using Query_t = NTSTATUS(NTAPI*)(HANDLE, int, void*, ULONG, ULONG*);
		static const auto query = reinterpret_cast<Query_t>(GetProcAddress(GetModuleHandleA("ntdll.dll"), "NtQueryInformationThread"));

		struct BasicInformation
		{
			NTSTATUS exitStatus;
			NT_TIB*  tib;
			void*    process;
			void*    thread;
			void*    affinity;
			LONG     priority;
			LONG     basePriority;
		};

		std::vector<Thread> threads;
		const auto          list = CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD, 0);
		if (!query || list == INVALID_HANDLE_VALUE) {
			return threads;
		}
		THREADENTRY32 entry{ .dwSize = sizeof(entry) };
		for (BOOL more = Thread32First(list, &entry); more; more = Thread32Next(list, &entry)) {
			if (entry.th32OwnerProcessID != GetCurrentProcessId() || entry.th32ThreadID == GetCurrentThreadId()) {
				continue;
			}
			const auto handle = OpenThread(THREAD_SUSPEND_RESUME | THREAD_GET_CONTEXT | THREAD_QUERY_INFORMATION, FALSE, entry.th32ThreadID);
			if (!handle) {
				continue;
			}
			BasicInformation basic{};
			if (query(handle, 0, &basic, sizeof(basic), nullptr) >= 0 && basic.tib) {
				threads.push_back({ entry.th32ThreadID, handle, reinterpret_cast<std::uint64_t>(basic.tib->StackBase) });
			} else {
				CloseHandle(handle);
			}
		}
		CloseHandle(list);
		return threads;
	}

	void Close(std::vector<Thread>& a_threads)
	{
		for (const auto& thread : a_threads) {
			CloseHandle(thread.handle);
		}
		a_threads.clear();
	}

	// Nothing in here may take a lock or memory: the stopped thread could hold the lock for it.
	bool Copy(const Thread& a_thread, Snapshot& a_to)
	{
		if (SuspendThread(a_thread.handle) == static_cast<DWORD>(-1)) {
			return false;
		}
		CONTEXT context;
		context.ContextFlags = CONTEXT_CONTROL;
		const bool known = GetThreadContext(a_thread.handle, &context);
		if (known) {
			a_to.rip = context.Rip;
			a_to.size = 0;
			if (context.Rsp % 8 == 0 && context.Rsp < a_thread.stackEnd && a_thread.stackEnd - context.Rsp < 64ull * 1024 * 1024) {
				a_to.size = static_cast<std::size_t>(std::min<std::uint64_t>(STACK, a_thread.stackEnd - context.Rsp)) / 8;
				const auto from = reinterpret_cast<const volatile std::uint64_t*>(context.Rsp);
				for (std::size_t i = 0; i < a_to.size; ++i) {
					a_to.stack[i] = from[i];
				}
			}
		}
		ResumeThread(a_thread.handle);
		return known;
	}

	// Values on the stack that point right behind a call. Some are left over from calls that have returned.
	bool AfterCall(std::uint64_t a_address)
	{
		const auto code = reinterpret_cast<const std::uint8_t*>(a_address);
		return code[-5] == 0xE8 || (code[-6] == 0xFF && code[-5] == 0x15) || (code[-2] == 0xFF && (code[-1] & 0x38) == 0x10) ||
		       (code[-3] == 0xFF && (code[-2] & 0x38) == 0x10) || (code[-6] == 0xFF && (code[-5] & 0x38) == 0x10);
	}

	bool IsReturn(std::uint64_t a_value, const Module* a_module)
	{
		if (!a_module || a_value < a_module->start + 0x1000 + 6) {
			return false;
		}
		MEMORY_BASIC_INFORMATION about{};
		constexpr DWORD          CODE{ PAGE_EXECUTE_READ | PAGE_EXECUTE_READWRITE | PAGE_EXECUTE_WRITECOPY };
		return VirtualQuery(reinterpret_cast<const void*>(a_value - 6), &about, sizeof(about)) && (about.Protect & CODE) && AfterCall(a_value);
	}

	std::string Describe(const Snapshot& a_snapshot, const std::vector<Module>& a_modules, const Module* a_game, bool& a_inGame)
	{
		const auto name = [&](std::uint64_t a_address) {
			const auto module = Find(a_modules, a_address);
			return module == a_game && module ? std::format("+{:X}", a_address - module->start) : module ? std::format("{}+{:X}", module->name, a_address - module->start) : std::string("?");
		};
		std::string text = name(a_snapshot.rip) + " <";
		std::size_t depth = 0;
		a_inGame = Find(a_modules, a_snapshot.rip) == a_game;
		for (std::size_t i = 0; i < a_snapshot.size && depth < DEPTH; ++i) {
			const auto value = a_snapshot.stack[i];
			const auto module = Find(a_modules, value);
			if (!IsReturn(value, module)) {
				continue;
			}
			if (module == a_game) {
				a_inGame = true;
			} else if (depth >= DEPTH / 2) {
				continue;  // so that those of the system and the driver leave room for the game's
			}
			text += " " + name(value);
			++depth;
		}
		return text;
	}

	void Watch()
	{
		SetThreadPriority(GetCurrentThread(), THREAD_PRIORITY_TIME_CRITICAL);
		const auto modules = Modules();
		const auto game = Find(modules, reinterpret_cast<std::uint64_t>(GetModuleHandleA(nullptr)));
		const auto snapshot = std::make_unique<Snapshot>();

		std::map<std::string, std::uint32_t> ofMain, ofOthers;
		// Ordinary frames, main thread only: in how many samples each call of the game is under way, and what runs.
		std::map<std::uint64_t, std::uint32_t> calls;
		std::map<std::string, std::uint32_t>   running;
		std::uint32_t                          ordinary = 0;
		// While the main thread waits for the frame's jobs: the same of the threads that run then.
		std::map<std::uint64_t, std::uint32_t> callsOfJobs;
		std::map<std::string, std::uint32_t>   runningJobs;
		std::uint32_t                          waiting = 0;
		std::uint32_t                          nothingRuns = 0;

		const auto count = [&](std::map<std::uint64_t, std::uint32_t>& a_calls) {
			std::set<std::uint64_t> once;
			for (std::size_t i = 0; i < snapshot->size; ++i) {
				const auto value = snapshot->stack[i];
				if (Find(modules, value) == game && IsReturn(value, game)) {
					once.insert(value - game->start);
				}
			}
			for (const auto call : once) {
				++a_calls[call];
			}
		};
		// The wait itself is a jump, so its caller is the first address of the game on the stack.
		const auto waitsForJobs = [&] {
			for (std::size_t i = 0; i < snapshot->size; ++i) {
				const auto value = snapshot->stack[i];
				if (Find(modules, value) == game && IsReturn(value, game)) {
					return value - game->start == WAITS_FOR_JOBS;
				}
			}
			return false;
		};
		auto         threads = Threads();
		auto         listed = Clock::now();
		std::int64_t seen = 0;
		std::int64_t sampled = 0;
		std::int64_t sampledOrdinary = 0;

		while (watching) {
			std::this_thread::sleep_for(2ms);
			const auto frame = lastFrame.load();
			const auto now = Now();
			const auto length = Clock::duration(now - frame);
			if (seen != frame) {
				seen = frame;
				sampled = 0;
			}
			if (length < LONG_FRAME) {
				if (length < 5ms && Clock::now() - listed > 2s) {
					Close(threads);
					threads = Threads();
					listed = Clock::now();
				} else if (Clock::duration(now - sampledOrdinary) >= BETWEEN_SAMPLES) {
					sampledOrdinary = now;
					const auto ofGame = std::ranges::find(threads, mainThread.load(), &Thread::id);
					if (ofGame != threads.end() && Copy(*ofGame, *snapshot)) {
						++ordinary;
						const auto module = Find(modules, snapshot->rip);
						++running[module ? module->name : std::string("?")];
						count(calls);
						if (Find(modules, snapshot->rip) != game && waitsForJobs()) {
							++waiting;
							bool any = false;
							for (const auto& thread : threads) {
								if (thread.id == mainThread || !Copy(thread, *snapshot)) {
									continue;
								}
								const auto where = Find(modules, snapshot->rip);
								if (where && (where->name == "ntdll.dll" || where->name == "win32u.dll")) {
									continue;  // waits, nearly always
								}
								any = true;
								++runningJobs[where ? where->name : std::string("?")];
								count(callsOfJobs);
							}
							nothingRuns += !any;
						}
					}
				}
				continue;
			}
			if (length > LOADING || (sampled != 0 && Clock::duration(now - sampled) < BETWEEN_SAMPLES)) {
				continue;  // a loading screen or a menu
			}
			sampled = now;
			++samples;
			for (const auto& thread : threads) {
				if (!Copy(thread, *snapshot)) {
					continue;
				}
				bool       inGame = false;
				const auto text = Describe(*snapshot, modules, game, inGame);
				if (thread.id == mainThread) {
					++ofMain[text];
				} else if (inGame) {
					++ofOthers[text];
				}
			}
		}
		Close(threads);

		std::uint32_t counted = 0;
		for (const auto& count : lengths) {
			counted += count;
		}
		const auto part = [&](double a_part) {
			std::uint32_t sum = 0;
			for (std::size_t ms = 0; ms < lengths.size(); ++ms) {
				sum += lengths[ms];
				if (sum > a_part * counted) {
					return ms;
				}
			}
			return lengths.size();
		};
		FrameLog::Write(std::format("frame watch: {} frames, {} over {} ms, {} samples of those; half under {} ms, 95% under {} ms, 99% under {} ms", frames.load(), longFrames.load(), LONG_FRAME.count(), samples.load(), part(0.5) + 1, part(0.95) + 1, part(0.99) + 1));
		for (std::size_t ms = static_cast<std::size_t>(LONG_FRAME.count()); ms < lengths.size(); ++ms) {
			if (lengths[ms] != 0) {
				FrameLog::Write(std::format("  {} ms{}: {}", ms, ms + 1 == lengths.size() ? " or more" : "", lengths[ms].load()));
			}
		}
		const auto tell = [](const char* a_who, const std::map<std::string, std::uint32_t>& a_stacks) {
			std::vector<std::pair<std::uint32_t, const std::string*>> order;
			for (const auto& [text, count] : a_stacks) {
				order.emplace_back(count, &text);
			}
			std::ranges::sort(order, std::greater{}, &std::pair<std::uint32_t, const std::string*>::first);
			for (std::size_t i = 0; i < std::min(order.size(), MOST_LINES); ++i) {
				FrameLog::Write(std::format("  {} {}x {}", a_who, order[i].first, *order[i].second));
			}
		};
		tell("main", ofMain);
		tell("other", ofOthers);
		const auto tellCalls = [](const char* a_who, const std::map<std::string, std::uint32_t>& a_running, const std::map<std::uint64_t, std::uint32_t>& a_calls) {
			for (const auto& [name, times] : a_running) {
				FrameLog::Write(std::format("  {}runs {}x {}", a_who, times, name));
			}
			std::vector<std::pair<std::uint32_t, std::uint64_t>> order;
			for (const auto& [call, times] : a_calls) {
				order.emplace_back(times, call);
			}
			std::ranges::sort(order, std::greater{});
			for (std::size_t i = 0; i < std::min(order.size(), MOST_CALLS); ++i) {
				FrameLog::Write(std::format("  {}call {}x +{:X}", a_who, order[i].first, order[i].second));
			}
		};
		FrameLog::Write(std::format("  ordinary frames: {} samples of the main thread, in {} it waits for the frame's jobs, in {} of those no other thread runs", ordinary, waiting, nothingRuns));
		tellCalls("", running, calls);
		tellCalls("jobs ", runningJobs, callsOfJobs);
		FrameLog::Write("frame watch: end");
	}
}

namespace FrameWatch
{
	void Frame()
	{
		const auto now = Now();
		const auto before = lastFrame.exchange(now);
		if (watching && ++frames > 1) {  // the first one began before the watch
			const auto length = Clock::duration(now - before);
			if (length < LOADING) {
				const auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(length).count();
				++lengths[std::min(static_cast<std::size_t>(ms), lengths.size() - 1)];
				if (length > LONG_FRAME) {
					++longFrames;
				}
			}
		}
		if (mainThread == 0) {
			mainThread = GetCurrentThreadId();
		}
	}

	bool Toggle()
	{
		if (watching.exchange(false)) {
			watcher->join();
			return false;
		}
		frames = longFrames = samples = 0;
		for (auto& count : lengths) {
			count = 0;
		}
		watching = true;
		delete watcher;
		watcher = new std::thread(Watch);
		return true;
	}

	std::string Status()
	{
		return std::format("frame watch: {}, {} frames, {} long ones, {} samples", watching ? "on" : "off", frames.load(), longFrames.load(), samples.load());
	}
}
