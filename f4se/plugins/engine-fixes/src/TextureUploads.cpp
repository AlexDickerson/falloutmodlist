// A thread that loads a texture hands its data to the thread that makes textures, and waits for an event. The data lies on the
// loading thread's stack and in a buffer that is freed afterwards. The game has 4096 such events, which take turns. When many
// things load at once, a texture can wait so long that its event is given to a newer request. That one's end wakes the thread
// too early, it goes on with its next texture, and the older request reads the wrong data. If that is too short, the graphics
// driver crashes (nvwgf2umx.dll, from BSD3DResourceCreator). Here the thread waits until its own request is done.
//
// 1.10.163 addresses

#include "Fixes.h"
#include "Hook.h"

#include <condition_variable>
#include <mutex>
#include <unordered_set>

namespace
{
	// Far longer than any upload takes. It ends the wait if a request is dropped.
	constexpr auto LONGEST{ 10s };

	struct Texture
	{
		std::byte              pad00[0x28];
		std::uint16_t          height;   // 28
		std::uint16_t          width;    // 2A
		std::uint8_t           mips;     // 2C
		std::uint8_t           format;   // 2D, DXGI
		std::uint16_t          pad2E;
		volatile std::uint32_t waiting;  // 30, requests for this texture that aren't done
	};
	static_assert(offsetof(Texture, format) == 0x2D && offsetof(Texture, waiting) == 0x30);

	struct Request
	{
		Texture*    texture;   // 00
		void*       resource;  // 08
		void*       view;      // 10
		const void* levels;    // 18, on the loading thread's stack
	};
	static_assert(offsetof(Request, levels) == 0x18);

	std::mutex                      mutex;
	std::condition_variable         done;
	std::unordered_set<const void*> open;  // by the address of the levels, which is unique while its thread waits

	std::atomic_uint32_t early{ 0 };

	enum class Mine
	{
		kNone,
		kNew,      // a texture's first data
		kReplaced  // a texture with more or less detail
	};
	thread_local Mine        mine{ Mine::kNone };
	thread_local const void* mineLevels{ nullptr };

	// Loading thread
	struct AskNew
	{
		static void Detour(void* a_creator, void* a_data)
		{
			mine = Mine::kNew;
			original(a_creator, a_data);
		}

		static inline decltype(&Detour) original{ nullptr };
	};

	// Loading thread. Without levels nobody waits.
	struct AskReplaced
	{
		static void Detour(void* a_creator, Texture* a_texture, std::uint32_t a_skipped, const void* a_levels)
		{
			if (a_levels) {
				const std::scoped_lock locked{ mutex };
				open.insert(a_levels);
				mine = Mine::kReplaced;
				mineLevels = a_levels;
			}
			original(a_creator, a_texture, a_skipped, a_levels);
		}

		static inline decltype(&Detour) original{ nullptr };
	};

	// The thread that makes textures
	struct Replace
	{
		static void Detour(void* a_creator, Request* a_request)
		{
			const auto levels = a_request->levels;  // the game clears it
			original(a_creator, a_request);
			if (levels) {
				{
					const std::scoped_lock locked{ mutex };
					open.erase(levels);
				}
				done.notify_all();
			}
		}

		static inline decltype(&Detour) original{ nullptr };
	};

	// Loading thread
	struct Wait
	{
		static void Detour(Texture* a_texture)
		{
			original(a_texture);

			const auto start = std::chrono::steady_clock::now();
			bool       finished = true;
			switch (std::exchange(mine, Mine::kNone)) {
			case Mine::kReplaced:
				{
					std::unique_lock locked{ mutex };
					if (!open.contains(mineLevels)) {
						return;
					}
					finished = done.wait_for(locked, LONGEST, []() { return !open.contains(mineLevels); });
					open.erase(mineLevels);
				}
				break;
			case Mine::kNew:
				if (a_texture->waiting == 0) {
					return;
				}
				while (a_texture->waiting != 0 && finished) {
					std::this_thread::sleep_for(1ms);
					finished = std::chrono::steady_clock::now() - start < LONGEST;
				}
				break;
			default:
				return;
			}
			if (const auto count = ++early; count <= 100 || !finished) {
				REX::INFO("texture uploads: woken too early, {} so far; {}x{}, format {}, {} after {} ms", count, a_texture->width, a_texture->height, a_texture->format, finished ? "done" : "GIVEN UP",
					std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now() - start).count());
			}
		}

		static inline decltype(&Detour) original{ nullptr };
	};

	template <class T, std::size_t N>
	bool Put(std::uint64_t a_id, const std::array<std::uint8_t, N>& a_expected)
	{
		const auto target = reinterpret_cast<void*>(REL::ID(a_id).address());
		if (std::memcmp(target, a_expected.data(), N) != 0) {
			REX::ERROR("texture uploads: {} isn't as expected", a_id);
			return false;
		}
		const auto error = Hook::Install(target, reinterpret_cast<void*>(&T::Detour), reinterpret_cast<void**>(&T::original));
		if (error) {
			REX::ERROR("texture uploads: could not hook {}: {}", a_id, error);
		}
		return !error;
	}
}

namespace Fixes
{
	bool TextureUploads()
	{
		// The end of a request first, so that none stays open
		return Put<Replace>(367479, std::to_array<std::uint8_t>({ 0x4C, 0x8B, 0xDC, 0x49, 0x89, 0x5B, 0x18, 0x57, 0x48, 0x83, 0xEC, 0x70, 0x48, 0x8B, 0xDA, 0x48, 0x8B, 0x12, 0x48 })) &&
		       Put<Wait>(1057917, std::to_array<std::uint8_t>({ 0x48, 0x85, 0xC9, 0x74, 0x1A, 0x83, 0x79, 0x30, 0x00, 0x76, 0x14, 0x48, 0x8B, 0x49, 0x20 })) &&
		       Put<AskReplaced>(96876, std::to_array<std::uint8_t>({ 0x48, 0x89, 0x5C, 0x24, 0x08, 0x48, 0x89, 0x6C, 0x24, 0x10, 0x48, 0x89, 0x74, 0x24, 0x18, 0x57, 0x41, 0x56, 0x41, 0x57 })) &&
		       Put<AskNew>(1426677, std::to_array<std::uint8_t>({ 0x48, 0x89, 0x5C, 0x24, 0x08, 0x48, 0x89, 0x6C, 0x24, 0x10, 0x48, 0x89, 0x74, 0x24, 0x18, 0x48, 0x89, 0x7C, 0x24, 0x20 }));
	}
}
