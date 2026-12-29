#include "TextureGuard.h"
#include "Hook.h"

// 1.10.163 addresses and layouts, read from the exe. UNVERIFIED in the game.

namespace
{
	using namespace std::chrono_literals;

	// Long enough for any upload. It ends the wait if a request is dropped, as may happen when the game closes.
	constexpr auto LONGEST{ 10s };

	std::atomic_uint32_t waits{ 0 };
	std::atomic_uint32_t early{ 0 };
	std::atomic_uint32_t dropped{ 0 };

	struct Texture
	{
		std::byte     pad00[0x20];
		void*         event;   // 20, one of 4096 that take turns
		std::uint16_t height;  // 28
		std::uint16_t width;   // 2A
		std::uint8_t  mips;    // 2C
		std::uint8_t  format;  // 2D, DXGI
	};
	static_assert(offsetof(Texture, format) == 0x2D);

	struct Request
	{
		Texture*      texture;   // 00
		void*         resource;  // 08
		void*         view;      // 10
		const void*   levels;    // 18, on the loading thread's stack
		std::uint32_t skipped;   // 20
	};
	static_assert(offsetof(Request, skipped) == 0x20);

	std::mutex                      lock;
	std::condition_variable         done;
	std::unordered_set<const void*> open;  // by the address of the levels, which is unique while its thread waits

	struct Mine
	{
		const void*   levels{ nullptr };
		std::byte*    creator{ nullptr };
		void*         event{ nullptr };
		std::uint64_t turn{ 0 };
	};
	thread_local Mine mine;

	// How many events have been given out so far
	std::uint64_t Turn(std::byte* a_creator)
	{
		return *reinterpret_cast<volatile std::uint64_t*>(a_creator + 0x99158);
	}

	// Loading thread: puts a new version of a texture in the queue
	struct Ask
	{
		static void Detour(std::byte* a_creator, Texture* a_texture, std::uint32_t a_skipped, const void* a_levels)
		{
			if (a_levels) {
				const std::scoped_lock locked{ lock };
				open.insert(a_levels);
			}
			const auto turn = Turn(a_creator);
			original(a_creator, a_texture, a_skipped, a_levels);
			if (a_levels) {
				mine = { a_levels, a_creator, a_texture->event, turn };
			}
		}

		static inline decltype(&Detour) original{ nullptr };
	};

	// Driver's thread: makes the texture from the data
	struct Create
	{
		static void Detour(void* a_creator, Request* a_request)
		{
			const auto levels = a_request->levels;  // the game clears it
			original(a_creator, a_request);
			if (levels) {
				{
					const std::scoped_lock locked{ lock };
					open.erase(levels);
				}
				done.notify_all();
			}
		}

		static inline decltype(&Detour) original{ nullptr };
	};

	// Loading thread: waits for the driver's thread
	struct Wait
	{
		static void Detour(Texture* a_texture)
		{
			original(a_texture);

			const auto asked = std::exchange(mine, {});
			if (!asked.levels) {
				return;
			}
			++waits;
			std::unique_lock locked{ lock };
			if (!open.contains(asked.levels)) {
				return;
			}
			const auto count = ++early;
			const auto turns = Turn(asked.creator) - asked.turn;
			const bool other = a_texture->event != asked.event;
			const auto start = std::chrono::steady_clock::now();
			const bool finished = done.wait_for(locked, LONGEST, [&]() { return !open.contains(asked.levels); });
			if (!finished) {
				open.erase(asked.levels);
				++dropped;
			}
			locked.unlock();
			if (count <= 100) {
				REX::INFO("woken too early: texture {}x{}, {} mips, format {}; {} events given out since, event {}; {} after {} ms", a_texture->width, a_texture->height, a_texture->mips,
					a_texture->format, turns, other ? "replaced by another request" : "still its own", finished ? "done" : "GIVEN UP",
					std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now() - start).count());
			}
		}

		static inline decltype(&Detour) original{ nullptr };
	};

	template <class T>
	bool Put(std::uint64_t a_id)
	{
		const auto error = Hook::Install(reinterpret_cast<void*>(REL::ID(a_id).address()), reinterpret_cast<void*>(&T::Detour), reinterpret_cast<void**>(&T::original));
		if (error) {
			REX::ERROR("could not hook {}: {}", a_id, error);
		}
		return !error;
	}
}

namespace TextureGuard
{
	bool Install()
	{
		// The end of a request first, so that none stays open
		return Put<Create>(367479) && Put<Wait>(1057917) && Put<Ask>(96876);
	}

	std::string Status()
	{
		return std::format("textures: {} waits, {} woken too early, {} given up", waits.load(), early.load(), dropped.load());
	}
}
