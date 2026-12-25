#include "Copies.h"

#include <array>
#include <atomic>
#include <charconv>
#include <chrono>
#include <cstring>
#include <format>

namespace
{
	using Clock = std::chrono::steady_clock;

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
		static inline std::atomic<Clock::rep>    worst{ 0 };
		static inline std::atomic<Clock::rep>    last{ 0 };
		static inline std::uint32_t              skipped{ 0 };
		static inline void (*original)(){ nullptr };

		static void Hook()
		{
			const auto now = Clock::now().time_since_epoch().count();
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
		if (copy) {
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

	std::optional<Frames> TakeFrames()
	{
		if (!DrawScene::original) {
			return std::nullopt;
		}
		const auto worst = std::chrono::duration<double, std::milli>(Clock::duration(DrawScene::worst.exchange(0))).count();
		return Frames{ DrawScene::count.exchange(0), DrawScene::drawn.exchange(0), worst };
	}
}
