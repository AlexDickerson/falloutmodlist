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

	constexpr auto          LONG_FRAME{ 20ms };
	constexpr auto          BETWEEN_SAMPLES{ 8ms };
	constexpr auto          LOADING{ 5s };
	constexpr std::size_t   STACK{ 64 * 1024 };
	constexpr std::size_t   MOST_FRAME{ 8 * 1024 };  // no longer frame is expected
	constexpr std::size_t   DEPTH{ 80 };
	constexpr std::size_t   MOST_LINES{ 150 };         // for each kind of thread
	constexpr std::uint64_t WAITS_FOR_JOBS{ 0xD39560 };      // 1.10.163: Main::OnIdle, behind the wait for the frame's jobs (#790315)
	constexpr std::uint64_t WAITS_FOR_DRAWING{ 0x1CD3324 };  // in #1412530, called by DrawWorld::MainAccum

	std::atomic<std::int64_t>  lastFrame{ 0 };
	std::atomic<std::uint32_t> mainThread{ 0 };
	std::atomic_bool           watching{ false };
	std::atomic_uint32_t       frames{ 0 };
	std::atomic_uint32_t       longFrames{ 0 };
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
		CONTEXT                              context{};
		std::uint64_t                        from{ 0 };  // where the copied piece of the stack was
		std::size_t                          size{ 0 };
		alignas(16) std::array<std::uint64_t, STACK / 8> stack{};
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
		a_to.context.ContextFlags = CONTEXT_CONTROL | CONTEXT_INTEGER;
		a_to.size = 0;
		const bool known = GetThreadContext(a_thread.handle, &a_to.context);
		const auto rsp = a_to.context.Rsp;
		if (known && rsp % 8 == 0 && rsp < a_thread.stackEnd && a_thread.stackEnd - rsp < 64ull * 1024 * 1024) {
			a_to.from = rsp;
			a_to.size = static_cast<std::size_t>(std::min<std::uint64_t>(STACK, a_thread.stackEnd - rsp)) / 8;
			const auto from = reinterpret_cast<const volatile std::uint64_t*>(rsp);
			for (std::size_t i = 0; i < a_to.size; ++i) {
				a_to.stack[i] = from[i];
			}
		}
		ResumeThread(a_thread.handle);
		return known && a_to.size != 0;
	}

	// Whether a value on the stack points right behind a call.
	bool IsReturn(std::uint64_t a_value, const Module* a_module)
	{
		if (!a_module || a_value < a_module->start + 0x1000 + 6) {
			return false;
		}
		MEMORY_BASIC_INFORMATION about{};
		constexpr DWORD          CODE{ PAGE_EXECUTE_READ | PAGE_EXECUTE_READWRITE | PAGE_EXECUTE_WRITECOPY };
		if (!VirtualQuery(reinterpret_cast<const void*>(a_value - 6), &about, sizeof(about)) || !(about.Protect & CODE)) {
			return false;
		}
		const auto code = reinterpret_cast<const std::uint8_t*>(a_value);
		return code[-5] == 0xE8 || (code[-6] == 0xFF && code[-5] == 0x15) || (code[-2] == 0xFF && (code[-1] & 0x38) == 0x10) ||
		       (code[-3] == 0xFF && (code[-2] & 0x38) == 0x10) || (code[-6] == 0xFF && (code[-5] & 0x38) == 0x10);
	}

	// One call back. A register that isn't what the function had makes it read anywhere, so it may fail.
	bool Step(DWORD64 a_image, PRUNTIME_FUNCTION a_entry, CONTEXT& a_context)
	{
		__try {
			void*   data = nullptr;
			DWORD64 established = 0;
			RtlVirtualUnwind(UNW_FLAG_NHANDLER, a_image, a_context.Rip, a_entry, &a_context, &data, &established, nullptr);
			return true;
		} __except (EXCEPTION_EXECUTE_HANDLER) {
			return false;
		}
	}

	// The calls under way, the innermost first, from the copy of the stack. The first is where the thread is.
	void Unwind(Snapshot& a_snapshot, const std::vector<Module>& a_modules, std::vector<std::uint64_t>& a_calls)
	{
		a_calls.clear();
		auto&      context = a_snapshot.context;
		const auto low = reinterpret_cast<std::uint64_t>(a_snapshot.stack.data());
		const auto high = low + a_snapshot.size * 8;
		const auto shift = low - a_snapshot.from;
		// Registers that point into the real stack have to point into the copy.
		const auto move = [&] {
			for (auto* reg : { &context.Rsp, &context.Rbp, &context.Rbx, &context.Rsi, &context.Rdi, &context.R11, &context.R12, &context.R13, &context.R14, &context.R15 }) {
				if (*reg >= a_snapshot.from && *reg < a_snapshot.from + a_snapshot.size * 8) {
					*reg += shift;
				}
			}
		};
		move();
		while (a_calls.size() < DEPTH) {
			a_calls.push_back(context.Rip);
			if (context.Rsp < low || context.Rsp + 8 > high || context.Rsp % 8 != 0) {
				return;
			}
			const auto  before = context.Rsp;
			DWORD64     image = 0;
			const auto  module = Find(a_modules, context.Rip);
			const auto  entry = module ? RtlLookupFunctionEntry(context.Rip, &image, nullptr) : nullptr;
			if (entry) {
				// A frame that reaches past the copy would be read from outside it.
				const auto frame = high - context.Rsp;
				if (frame < MOST_FRAME && a_snapshot.size == STACK / 8) {
					return;
				}
				if (!Step(image, entry, context)) {
					return;
				}
			} else {
				context.Rip = *reinterpret_cast<const std::uint64_t*>(context.Rsp);
				context.Rsp += 8;
			}
			move();
			if (context.Rsp <= before || context.Rsp > high) {
				return;
			}
			if (context.Rip == 0) {
				return;
			}
			if (!Find(a_modules, context.Rip)) {
				// Code made at run time, by a hook for example: go on at the next return address.
				bool found = false;
				for (auto at = context.Rsp; at + 8 <= high && at < context.Rsp + 0x400; at += 8) {
					const auto value = *reinterpret_cast<const std::uint64_t*>(at);
					if (IsReturn(value, Find(a_modules, value))) {
						context.Rip = value;
						context.Rsp = at + 8;
						found = true;
						break;
					}
				}
				if (!found) {
					return;
				}
			}
		}
	}

	enum State : std::size_t
	{
		kRuns,     // the main thread does something, or waits for something else
		kJobs,     // it waits for the frame's jobs
		kDrawing,  // it waits for what other threads prepare for drawing
		kStates
	};

	// Calls by their caller, from the start of the thread. One node for calls in a row in the same other module.
	struct Node
	{
		std::array<std::uint32_t, kStates> count{};
		std::map<std::uint64_t, Node>      calls;
	};

	std::uint32_t Sum(const Node& a_node) { return a_node.count[kRuns] + a_node.count[kJobs] + a_node.count[kDrawing]; }

	void Tell(const std::string& a_line, const Node& a_node, std::size_t a_depth, std::uint32_t a_least, const std::vector<Module>& a_modules, const Module* a_game, std::size_t& a_left)
	{
		std::vector<std::pair<std::uint64_t, const Node*>> order;
		for (const auto& [address, node] : a_node.calls) {
			if (Sum(node) >= a_least) {
				order.emplace_back(address, &node);
			}
		}
		std::ranges::sort(order, std::greater{}, [](const auto& a_entry) { return Sum(*a_entry.second); });
		const auto name = [&](std::uint64_t a_address) {
			const auto module = Find(a_modules, a_address);
			return !module ? std::string("?") : module == a_game ? std::format("+{:X}", a_address - module->start) : module->name;
		};
		// A call that is under way in the same samples goes on the same line.
		if (order.size() == 1 && order[0].second->count == a_node.count && !a_line.empty()) {
			return Tell(a_line + " " + name(order[0].first), *order[0].second, a_depth, a_least, a_modules, a_game, a_left);
		}
		if (!a_line.empty()) {
			if (a_left == 0) {
				return;
			}
			--a_left;
			FrameLog::Write(std::format("  {}{} {}/{}/{} {}", a_depth, std::string(a_depth, '.'), a_node.count[kRuns], a_node.count[kJobs], a_node.count[kDrawing], a_line));
		}
		for (const auto& [address, node] : order) {
			Tell(name(address), *node, a_depth + 1, a_least, a_modules, a_game, a_left);
		}
	}

	void Watch()
	{
		SetThreadPriority(GetCurrentThread(), THREAD_PRIORITY_TIME_CRITICAL);
		const auto modules = Modules();
		const auto game = Find(modules, reinterpret_cast<std::uint64_t>(GetModuleHandleA(nullptr)));
		const auto snapshot = std::make_unique<Snapshot>();

		std::map<DWORD, Node>          trees;
		std::map<DWORD, std::uint32_t> useless;  // samples of a thread without a call of the game
		std::vector<std::uint64_t>     calls;
		std::array<std::uint32_t, kStates> states{};
		auto                           threads = Threads();
		auto                           listed = Clock::now();

		const auto sample = [&](const Thread& a_thread) {
			if (!Copy(a_thread, *snapshot)) {
				return false;
			}
			Unwind(*snapshot, modules, calls);
			return true;
		};
		const auto under = [&](std::uint64_t a_offset) {
			return std::ranges::find(calls, game->start + a_offset) != calls.end();
		};

		while (watching && game) {
			std::this_thread::sleep_for(BETWEEN_SAMPLES);
			const auto length = Clock::duration(Now() - lastFrame.load());
			if (length > LOADING) {
				continue;  // a loading screen or a menu
			}
			if (Clock::now() - listed > 5s) {
				Close(threads);
				threads = Threads();
				listed = Clock::now();
			}
			const auto ofGame = std::ranges::find(threads, mainThread.load(), &Thread::id);
			if (ofGame == threads.end() || !sample(*ofGame)) {
				continue;
			}
			const auto state = under(WAITS_FOR_JOBS) ? kJobs : under(WAITS_FOR_DRAWING) ? kDrawing : kRuns;
			++states[state];
			const auto add = [&](DWORD a_id) {
				auto* node = &trees[a_id];
				++node->count[state];
				const Module* before = nullptr;
				for (auto call = calls.rbegin(); call != calls.rend(); ++call) {
					const auto module = Find(modules, *call);
					if (module != game && module == before) {
						continue;
					}
					before = module;
					node = &node->calls[module && module != game ? module->start : *call];
					++node->count[state];
				}
			};
			add(ofGame->id);
			for (const auto& thread : threads) {
				if (thread.id == mainThread || useless[thread.id] > 20 || !sample(thread)) {
					continue;
				}
				if (std::ranges::none_of(calls, [&](const auto a_call) { return Find(modules, a_call) == game; })) {
					++useless[thread.id];
					continue;
				}
				add(thread.id);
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
		FrameLog::Write(std::format("frame watch: {} frames, {} over {} ms; half under {} ms, 95% under {} ms, 99% under {} ms", frames.load(), longFrames.load(), LONG_FRAME.count(), part(0.5) + 1, part(0.95) + 1, part(0.99) + 1));
		const auto all = states[kRuns] + states[kJobs] + states[kDrawing];
		FrameLog::Write(std::format("  {} samples; the main thread runs in {}, waits for the frame's jobs in {}, waits for the preparation of drawing in {}", all, states[kRuns], states[kJobs], states[kDrawing]));
		// Threads doing the same work, like the job threads, count as one.
		std::map<std::uint64_t, Node> kinds;
		const auto merge = [](auto&& a_self, Node& a_to, const Node& a_from) -> void {
			for (std::size_t i = 0; i < kStates; ++i) {
				a_to.count[i] += a_from.count[i];
			}
			for (const auto& [address, node] : a_from.calls) {
				a_self(a_self, a_to.calls[address], node);
			}
		};
		for (const auto& [id, tree] : trees) {
			// The thread's first call of the game.
			const Node* node = &tree;
			std::uint64_t first = 0;
			while (!node->calls.empty() && first == 0) {
				const auto largest = std::ranges::max_element(node->calls, {}, [](const auto& a_entry) { return Sum(a_entry.second); });
				if (Find(modules, largest->first) == game) {
					first = largest->first;
				}
				node = &largest->second;
			}
			merge(merge, kinds[id == mainThread ? 0 : first], tree);
		}
		const auto least = std::max<std::uint32_t>(2, all / 100);
		for (const auto& [first, tree] : kinds) {
			FrameLog::Write(std::format("  thread {}: {}/{}/{}", first == 0 ? std::string("main") : std::format("+{:X}", first - (game ? game->start : 0)), tree.count[kRuns], tree.count[kJobs], tree.count[kDrawing]));
			std::size_t left = MOST_LINES;
			Tell("", tree, 0, least, modules, game, left);
		}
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
		frames = longFrames = 0;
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
		return std::format("frame watch: {}, {} frames, {} long ones", watching ? "on" : "off", frames.load(), longFrames.load());
	}
}
