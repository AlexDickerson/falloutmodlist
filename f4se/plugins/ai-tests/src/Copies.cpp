#include "Copies.h"

#include <array>
#include <atomic>
#include <charconv>
#include <chrono>
#include <cstring>
#include <format>

namespace
{
	using RealClock = std::chrono::steady_clock;

	std::optional<std::uint32_t> Variable(const char* a_name)
	{
		std::array<char, 16> text{};
		const auto           length = REX::W32::GetEnvironmentVariableA(a_name, text.data(), static_cast<std::uint32_t>(text.size()));
		if (length == 0) {
			return std::nullopt;
		}
		std::uint32_t value = 0;
		const auto    end = text.data() + length;
		if (length >= text.size() || std::from_chars(text.data(), end, value).ptr != end) {
			REX::ERROR("{} is not a number, so it is ignored", a_name);
			return std::nullopt;
		}
		return value;
	}

	std::optional<std::uint32_t> copy;
	std::optional<std::uint32_t> drawEvery;
	std::optional<std::uint32_t> fixedStep;

	// The game's main timer. With a clamp set, its update ignores the real clock: the frame's delta is the clamp and
	// lastTime goes up by the same amount, fractions carried over. The game's own iFPSClamp setting does just this.
	// lastTime is at another place than in CommonLibF4's struct, which has the layout of a later version.
	namespace Timer
	{
		constexpr float MOST_FRAMES{ 199.0f };  // what the game accepts for iFPSClamp

		std::atomic_bool                       fixed{ false };
		std::optional<RealClock::time_point>   start;
		std::uint64_t                          startTime{ 0 };

		std::uint64_t LastTime()
		{
			return RE::BSTimer::GetSingleton()->QLastTime(REX::FModule::Runtime::kOG);
		}
	}

	// Main::StartUp quits if a window of the game exists: test rax, rax; je <go on>. This makes the jump unconditional.
	bool AllowOtherCopies()
	{
		constexpr std::uint64_t               START_UP{ 665510 };
		constexpr std::ptrdiff_t              TEST{ 0x69 };
		constexpr std::array<std::uint8_t, 5> CODE{ 0x48, 0x85, 0xC0, 0x74, 0x17 };
		constexpr std::uint8_t                JMP{ 0xEB };

		const auto address = REL::ID(START_UP).address() + TEST;
		return std::memcmp(reinterpret_cast<const void*>(address), CODE.data(), CODE.size()) == 0 &&
		       REL::WriteSafeData(address + 3, JMP);
	}

	// Keeps a copy in the background: its window opens behind the others, never takes the focus and leaves the mouse
	// alone. The game runs on without the focus with bAlwaysActive=1. Replaces the game's own imports only.
	namespace Background
	{
		using REX::W32::HWND;

		constexpr std::uint32_t WS_EX_APPWINDOW{ 0x00040000 };   // still in the taskbar
		constexpr std::uint32_t WS_EX_NOACTIVATE{ 0x08000000 };  // not even when clicked
		constexpr std::uint32_t SWP_NOSIZE{ 0x1 };
		constexpr std::uint32_t SWP_NOMOVE{ 0x2 };
		constexpr std::uint32_t SWP_NOACTIVATE{ 0x10 };
		constexpr int           SW_SHOWNORMAL{ 1 };
		constexpr int           SW_SHOWNOACTIVATE{ 4 };
		constexpr int           SW_SHOW{ 5 };
		constexpr int           SW_SHOWNA{ 8 };

		HWND Bottom() { return reinterpret_cast<HWND>(std::uintptr_t{ 1 }); }

		HWND (*createWindow)(std::uint32_t, const char*, const char*, std::uint32_t, int, int, int, int, HWND, void*, void*, void*){ nullptr };
		int (*showWindow)(HWND, int){ nullptr };
		int (*setWindowPos)(HWND, HWND, int, int, int, int, std::uint32_t){ nullptr };

		HWND CreateWindowHook(std::uint32_t a_exStyle, const char* a_class, const char* a_name, std::uint32_t a_style, int a_x, int a_y,
			int a_width, int a_height, HWND a_parent, void* a_menu, void* a_instance, void* a_param)
		{
			return createWindow(a_exStyle | WS_EX_APPWINDOW | WS_EX_NOACTIVATE, a_class, a_name, a_style, a_x, a_y, a_width, a_height, a_parent, a_menu, a_instance, a_param);
		}

		int ShowWindowHook(HWND a_window, int a_command)
		{
			if (a_command == SW_SHOW) {
				a_command = SW_SHOWNA;
			} else if (a_command == SW_SHOWNORMAL) {
				a_command = SW_SHOWNOACTIVATE;
			}
			const auto result = showWindow(a_window, a_command);
			setWindowPos(a_window, Bottom(), 0, 0, 0, 0, SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE);
			return result;
		}

		int SetWindowPosHook(HWND a_window, HWND, int a_x, int a_y, int a_width, int a_height, std::uint32_t a_flags)
		{
			return setWindowPos(a_window, Bottom(), a_x, a_y, a_width, a_height, a_flags | SWP_NOACTIVATE);
		}

		int  SetForegroundWindowHook(HWND) { return 1; }
		HWND SetFocusHook(HWND) { return nullptr; }
		int  ClipCursorHook(const void*) { return 1; }
		int  SetCursorPosHook(int, int) { return 1; }

		template <class F>
		bool Replace(const char* a_name, F* a_hook, F** a_original = nullptr)
		{
			const auto before = REX::FModule::GetExecutingModule().SetImportFunctionAddress(a_name, "USER32.dll", reinterpret_cast<std::uintptr_t>(a_hook));
			if (a_original) {
				*a_original = reinterpret_cast<F*>(before);
			}
			return before != 0;
		}

		bool Install()
		{
			// SetWindowPos first, because the hook of ShowWindow needs it.
			return Replace("SetWindowPos", SetWindowPosHook, &setWindowPos) && Replace("ShowWindow", ShowWindowHook, &showWindow) &&
			       Replace("CreateWindowExA", CreateWindowHook, &createWindow) && Replace("SetForegroundWindow", SetForegroundWindowHook) &&
			       Replace("SetFocus", SetFocusHook) && Replace("ClipCursor", ClipCursorHook) && Replace("SetCursorPos", SetCursorPosHook);
		}
	}

	// Main::DrawWorld_And_UI calls DrawWorld::Render_PreUI for the whole 3D scene: what is in view, shadows, light and
	// effects. The game itself leaves this call out while it shows a frozen frame behind a menu.
	struct DrawScene
	{
		static constexpr std::uint64_t  CALLER{ 408683 };
		static constexpr std::ptrdiff_t CALL{ 0xDA };
		static constexpr std::uint64_t  TARGET{ 984743 };

		static inline std::atomic_bool skipping{ false };

		static inline std::atomic_uint32_t       count{ 0 };
		static inline std::atomic_uint32_t       drawn{ 0 };
		static inline std::atomic<RealClock::rep> worst{ 0 };
		static inline std::atomic<RealClock::rep> last{ 0 };
		static inline std::uint32_t              skipped{ 0 };
		static inline void (*original)(){ nullptr };

		static void Hook()
		{
			const auto now = RealClock::now().time_since_epoch().count();
			const auto before = last.exchange(now);
			if (before != 0 && now - before > worst) {
				worst = now - before;
			}
			++count;
			if (skipping && drawEvery && (*drawEvery == 0 || ++skipped < *drawEvery)) {
				return;
			}
			skipped = 0;
			++drawn;
			original();
		}

		static bool Install()
		{
			const auto   call = REL::ID(CALLER).address() + CALL;
			const auto   target = REL::ID(TARGET).address();
			std::int32_t distance = 0;
			std::memcpy(&distance, reinterpret_cast<const void*>(call + 1), sizeof(distance));
			if (*reinterpret_cast<const std::uint8_t*>(call) != 0xE8 || call + 5 + distance != target) {
				return false;
			}
			original = reinterpret_cast<decltype(original)>(target);
			REL::GetTrampoline().write_call<5>(call, Hook);
			return true;
		}
	};
}

namespace Copies
{
	void Load()
	{
		copy = Variable("IRONMAN_COPY");
		drawEvery = Variable("IRONMAN_DRAW_EVERY");
		fixedStep = Variable("IRONMAN_FIXED_STEP");
		if (copy) {
			if (!Background::Install()) {
				REX::ERROR("copy {}: could not keep the window fully in the background", *copy);
			}
			if (AllowOtherCopies()) {
				REX::INFO("copy {}: other copies of the game may run", *copy);
			} else {
				REX::ERROR("copy {}: the game's check for another copy is not where it was expected, so it stays on", *copy);
			}
		}
	}

	std::filesystem::path Folder(const std::filesystem::path& a_folder)
	{
		return copy ? a_folder / std::format("copy-{}", *copy) : a_folder;
	}

	std::optional<std::string> Start()
	{
		if (!copy && !drawEvery) {
			return std::nullopt;
		}
		if (!DrawScene::Install()) {
			drawEvery.reset();
			REX::ERROR("the call that draws the world is not where it was expected, so every frame is drawn and none is counted");
			return "every frame is drawn, frames are not counted: another plugin changed the call";
		}
		return std::format("copy {}; world drawn: {}", copy ? std::to_string(*copy) : "-",
			!drawEvery ? "always" : *drawEvery == 0 ? "never during tests" : std::format("every {} frames during tests", *drawEvery));
	}

	void AllowSkipping(bool a_allow)
	{
		DrawScene::skipping = a_allow;
	}

	std::optional<std::string> StartFixedStep()
	{
		if (!fixedStep || *fixedStep == 0 || Timer::fixed) {
			return std::nullopt;
		}
		const auto timer = RE::BSTimer::GetSingleton();
		if (static_cast<float>(*fixedStep) > Timer::MOST_FRAMES || *fixedStep < 30) {
			REX::ERROR("a fixed step of 1/{} s is not usable, so tests run in real time", *fixedStep);
			return "real time: the fixed step has to be 1/30 to 1/199 s";
		}
		if (timer->clamp != 0.0f) {
			REX::ERROR("the game's timer already has a clamp of {} ms, so tests run in real time", timer->clamp);
			return "real time: something else already holds the game's timer";
		}
		Timer::startTime = Timer::LastTime();
		Timer::start = RealClock::now();
		timer->clampRemainder = 0.0f;
		timer->clamp = 1000.0f / static_cast<float>(*fixedStep);
		Timer::fixed = true;
		REX::INFO("every frame counts as 1/{} s from now on", *fixedStep);
		return std::format("every frame counts as 1/{} s", *fixedStep);
	}

	bool FixedStep() { return Timer::fixed; }

	Clock::time_point Clock::now()
	{
		return Timer::fixed ? *Timer::start + std::chrono::milliseconds(Timer::LastTime() - Timer::startTime) : RealClock::now();
	}

	std::optional<Frames> TakeFrames()
	{
		if (!DrawScene::original) {
			return std::nullopt;
		}
		const auto worst = std::chrono::duration<double, std::milli>(RealClock::duration(DrawScene::worst.exchange(0))).count();
		return Frames{ DrawScene::count.exchange(0), DrawScene::drawn.exchange(0), worst };
	}
}
