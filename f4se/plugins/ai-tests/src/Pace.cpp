#include "Pace.h"

#include "Copies.h"

#include <REX/W32/KERNEL32.h>

#include <array>
#include <atomic>
#include <condition_variable>
#include <cstring>
#include <format>
#include <mutex>
#include <thread>

namespace
{
	using RealClock = std::chrono::steady_clock;
	using namespace std::chrono_literals;

	std::uint32_t step{ 0 };   // frames per second of game time
	std::uint32_t speed{ 0 };  // times real time, 0: no limit
	std::uint32_t paths{ 0 };  // per frame, 0: not tied to frames

	// The game's main timer. With a clamp set, its update ignores the real clock: the frame's delta is the clamp and
	// lastTime goes up by the same amount, fractions carried over. The game's own iFPSClamp setting does just this.
	namespace Timer
	{
		constexpr std::uint32_t FEWEST{ 30 };
		constexpr std::uint32_t MOST{ 199 };  // what the game accepts for iFPSClamp

		std::atomic_bool      wanted{ false };
		std::atomic_bool      fixed{ false };
		RealClock::time_point start;
		std::uint64_t         startTime{ 0 };

		// At another place than in CommonLibF4's struct, which has the layout of a later version.
		std::uint64_t LastTime() { return RE::BSTimer::GetSingleton()->QLastTime(REX::FModule::Runtime::kOG); }

		void Fix()
		{
			const auto timer = RE::BSTimer::GetSingleton();
			startTime = LastTime();
			start = RealClock::now();
			timer->clampRemainder = 0.0f;
			timer->clamp = 1000.0f / static_cast<float>(step);
			fixed = true;
		}
	}

	// One thread of the game builds all paths, one after the other. Before each further one it calls Sleep(1), which can
	// take a whole frame at 60 fps. When frames are ten times as fast, enemies would wait ten times as long for a path. So
	// with a fixed step it pauses until the next frame instead, once it has built its share, and the frame waits for it.
	namespace PathServer
	{
		constexpr std::uint64_t               THREAD{ 382823 };
		constexpr std::ptrdiff_t              SLEEP{ 0x209 };
		constexpr std::array<std::uint8_t, 2> CODE{ 0xFF, 0x15 };
		constexpr std::uint64_t               OBJECT{ 265402 };

		constexpr auto LONGEST_PAUSE = 50ms;  // the main loop can stand still, such as while it loads
		constexpr auto LONGEST_HOLD = 17ms;   // what a frame has at normal speed

		std::atomic_bool installed{ false };

		std::mutex              mutex;
		std::condition_variable changed;
		std::uint64_t           frame{ 0 };
		std::uint32_t           built{ 0 };  // further paths in this frame
		bool                    pausing{ false };

		// Counted for the trace.
		std::atomic_uint32_t           frames{ 0 };
		std::atomic_uint32_t           mostWaiting{ 0 };
		std::atomic_uint32_t           pauses{ 0 };
		std::atomic<RealClock::rep>    pauseTime{ 0 };
		std::atomic<RealClock::rep>    holdTime{ 0 };

		template <class T>
		T Field(std::ptrdiff_t a_offset)
		{
			const auto object = *reinterpret_cast<const std::uintptr_t*>(REL::ID(OBJECT).address());
			return object ? *reinterpret_cast<const volatile T*>(object + a_offset) : T{};
		}

		std::uint32_t Waiting() { return Field<std::uint32_t>(0x5B14) - Field<std::uint32_t>(0x5B18); }
		bool          Idle() { return Field<std::uintptr_t>(0x50) == 0 && Field<std::uint32_t>(0xA8) == 0; }

		// On the pathfinding thread, in place of its Sleep(1).
		void Pause(std::uint32_t a_milliseconds)
		{
			const auto before = RealClock::now();
			if (Timer::fixed && paths != 0) {
				std::unique_lock lock{ mutex };
				if (++built < paths) {
					return;
				}
				pausing = true;
				const auto now = frame;
				if (!changed.wait_for(lock, LONGEST_PAUSE, [&]() { return frame != now; })) {
					pausing = false;
				}
			} else {
				REX::W32::Sleep(a_milliseconds);
			}
			++pauses;
			pauseTime += (RealClock::now() - before).count();
		}

		// On the main thread, between two frames.
		void EndFrame()
		{
			++frames;
			if (const auto waiting = Waiting(); waiting < 100000 && waiting > mostWaiting) {
				mostWaiting = waiting;
			}
			if (!Timer::fixed || paths == 0) {
				return;
			}
			const auto before = RealClock::now();
			while (!Idle() && RealClock::now() - before < LONGEST_HOLD) {
				{
					const std::scoped_lock lock{ mutex };
					if (pausing) {
						break;
					}
				}
				std::this_thread::yield();
			}
			holdTime += (RealClock::now() - before).count();
			{
				const std::scoped_lock lock{ mutex };
				++frame;
				built = 0;
				pausing = false;  // here, because the thread may wake up only after the next frame has ended
			}
			changed.notify_all();
		}

		bool Install()
		{
			const auto address = REL::ID(THREAD).address() + SLEEP;
			if (std::memcmp(reinterpret_cast<const void*>(address), CODE.data(), CODE.size()) != 0) {
				return false;
			}
			REL::GetTrampoline().write_call<6>(address, Pause);
			return true;
		}
	}

	// Sleeps to within a fraction of a millisecond, which Sleep can't, and leaves the processor to the other copies.
	class Waiter
	{
	public:
		Waiter()
		{
			constexpr std::uint32_t HIGH_RESOLUTION{ 0x2 };
			constexpr std::uint32_t ALL_ACCESS{ 0x1F0003 };

			const auto kernel = REX::W32::GetModuleHandleA("kernel32.dll");
			const auto create = reinterpret_cast<void* (*)(void*, const wchar_t*, std::uint32_t, std::uint32_t)>(REX::W32::GetProcAddress(kernel, "CreateWaitableTimerExW"));
			set = reinterpret_cast<decltype(set)>(REX::W32::GetProcAddress(kernel, "SetWaitableTimer"));
			timer = create && set ? create(nullptr, nullptr, HIGH_RESOLUTION, ALL_ACCESS) : nullptr;
		}

		void Until(RealClock::time_point a_time)
		{
			using Ticks = std::chrono::duration<std::int64_t, std::ratio<1, 10'000'000>>;
			const auto left = std::chrono::duration_cast<Ticks>(a_time - RealClock::now()).count();
			if (left <= 0) {
				return;
			}
			const std::int64_t due = -left;  // from now
			if (timer && set(timer, &due, 0, nullptr, nullptr, 0)) {
				REX::W32::WaitForSingleObject(timer, 100);
			} else {
				std::this_thread::sleep_until(a_time);
			}
		}

	private:
		void* timer{ nullptr };
		int (*set)(void*, const std::int64_t*, std::int32_t, void*, void*, int){ nullptr };
	};

	// Main::Run calls Main::OnIdle once per round, in menus and in play.
	struct MainLoop
	{
		static constexpr std::uint64_t               RUN{ 1125396 };
		static constexpr std::ptrdiff_t              CALL{ 0xBB };
		static constexpr std::array<std::uint8_t, 5> CODE{ 0xE8, 0x50, 0x20, 0x00, 0x00 };
		static constexpr std::uint32_t               MENU_FRAMES{ 60 };

		static inline void (*original)(void*){ nullptr };

		static void Hook(void* a_main)
		{
			static Waiter                waiter;
			static RealClock::time_point next{ RealClock::now() };

			if (PathServer::installed) {
				PathServer::EndFrame();
			}
			if (Timer::wanted.exchange(false)) {
				Timer::Fix();
			}
			// Without a limit, the main menu runs at over 1000 frames a second, and the graphics driver has crashed there.
			const auto limit = Timer::fixed ? speed * step : step != 0 ? MENU_FRAMES : 0;
			if (limit != 0) {
				waiter.Until(next);
				next = std::max(next, RealClock::now() - 100ms) + std::chrono::nanoseconds(1'000'000'000 / limit);
			}
			original(a_main);
		}

		static bool Install()
		{
			const auto call = REL::ID(RUN).address() + CALL;
			if (std::memcmp(reinterpret_cast<const void*>(call), CODE.data(), CODE.size()) != 0) {
				return false;
			}
			original = reinterpret_cast<decltype(original)>(REL::GetTrampoline().write_call<5>(call, Hook));
			return true;
		}
	};

	bool ready{ false };
}

namespace Pace
{
	void Load()
	{
		const auto wanted = Copies::Variable("IRONMAN_FIXED_STEP");
		if (!wanted) {
			return;
		}
		step = *wanted;
		speed = Copies::Variable("IRONMAN_SPEED").value_or(0);
		paths = Copies::Variable("IRONMAN_PATHS").value_or(0);
		ready = MainLoop::Install();
		if (!ready) {
			REX::ERROR("the main loop is not what was expected, so tests run in real time");
			return;
		}
		PathServer::installed = PathServer::Install();
		if (!PathServer::installed) {
			REX::ERROR("the pathfinding thread is not what was expected, so it is left alone");
		}
	}

	std::optional<std::string> StartFixedStep()
	{
		if (step == 0 || Timer::fixed) {
			return std::nullopt;
		}
		if (!ready) {
			return "real time: the main loop is not what was expected";
		}
		if (step < Timer::FEWEST || step > Timer::MOST) {
			return std::format("real time: the fixed step has to be 1/{} to 1/{} s", Timer::FEWEST, Timer::MOST);
		}
		if (RE::BSTimer::GetSingleton()->clamp != 0.0f) {
			return "real time: something else already holds the game's timer";
		}
		Timer::wanted = true;
		return std::format("every frame counts as 1/{} s; speed {}; paths {}", step,
			speed == 0 ? "without a limit" : std::format("at most {} times real time", speed),
			paths == 0 || !PathServer::installed ? "in real time" : std::format("up to {} per frame", paths));
	}

	bool FixedStep() { return Timer::fixed; }

	Clock::time_point Clock::now()
	{
		return Timer::fixed ? Timer::start + std::chrono::milliseconds(Timer::LastTime() - Timer::startTime) : RealClock::now();
	}

	std::optional<Paths> TakePaths()
	{
		if (!PathServer::installed) {
			return std::nullopt;
		}
		const auto milliseconds = [](RealClock::rep a_time, std::uint32_t a_count) {
			return a_count == 0 ? 0.0 : std::chrono::duration<double, std::milli>(RealClock::duration(a_time)).count() / a_count;
		};
		const auto frames = PathServer::frames.exchange(0);
		const auto pauses = PathServer::pauses.exchange(0);
		return Paths{ frames, PathServer::mostWaiting.exchange(0), pauses, milliseconds(PathServer::pauseTime.exchange(0), pauses),
			milliseconds(PathServer::holdTime.exchange(0), frames) };
	}
}
