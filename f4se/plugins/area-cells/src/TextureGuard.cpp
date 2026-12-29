#include "TextureGuard.h"
#include "Hook.h"

// 1.10.163 addresses and layouts, read from the exe. UNVERIFIED in the game.

namespace
{
	std::atomic_uint32_t checked{ 0 };
	std::atomic_uint32_t cut{ 0 };
	std::atomic_uint32_t unknown{ 0 };

	struct Texture
	{
		std::byte     pad00[0x28];
		std::uint16_t height;  // 28
		std::uint16_t width;   // 2A
		std::uint8_t  mips;    // 2C
		std::uint8_t  format;  // 2D, DXGI
	};

	struct Level  // D3D11_SUBRESOURCE_DATA
	{
		const void*   data;
		std::uint32_t rowPitch;
		std::uint32_t slicePitch;
	};

	struct Request
	{
		const Texture* texture;       // 00
		void*          resource;      // 08
		void*          view;          // 10
		Level*         levels;        // 18
		std::uint32_t  skipped;       // 20, mips left out at the top
	};
	static_assert(offsetof(Request, skipped) == 0x20);

	std::string Hex(const void* a_data, std::size_t a_size)
	{
		std::string text;
		for (std::size_t i = 0; i < a_size; ++i) {
			text += std::format("{:02x}", static_cast<const std::uint8_t*>(a_data)[i]);
		}
		return text;
	}

	struct CreateTexture
	{
		static void Detour(void* a_creator, Request* a_request)
		{
			Check(*a_request);
			original(a_creator, a_request);
		}

		static void Check(const Request& a_request)
		{
			const auto texture = a_request.texture;
			if (!texture || !a_request.levels || a_request.skipped >= texture->mips) {
				return;
			}
			const auto format = texture->format;
			const bool blocks = (format >= 70 && format <= 84) || (format >= 94 && format <= 99);  // BC1 to BC7
			if (format >= 100) {
				++unknown;
				return;
			}
			++checked;
			const std::uint32_t count = texture->mips - a_request.skipped;
			for (std::uint32_t i = 0; i < count; ++i) {
				auto&      level = a_request.levels[i];
				const auto height = std::max<std::uint32_t>(1, texture->height >> (a_request.skipped + i));
				const auto rows = blocks ? (height + 3) / 4 : height;
				const auto size = static_cast<std::size_t>(level.rowPitch) * rows;
				const auto readable = level.data ? Hook::Readable(level.data, size) : 0;
				if (readable >= size) {
					continue;
				}
				if (++cut <= 50) {
					const auto top = a_request.levels[0];
					REX::WARN("texture with missing data: {}x{}, {} mips, {} skipped, format {}, level {} at {} needs {} bytes (row {}, rows {}), readable {}; level 0 starts {}",
						texture->width, texture->height, texture->mips, a_request.skipped, format, i, level.data, size, level.rowPitch, rows, readable,
						top.data && Hook::Readable(top.data, 64) >= 64 ? Hex(top.data, 64) : "unreadable");
				}
				// Never freed: the driver copies it at once, and this is rare.
				static std::mutex                                                   lock;
				static std::unordered_map<std::size_t, std::unique_ptr<std::byte[]>> black;
				const std::scoped_lock                                              locked{ lock };
				auto&                                                               memory = black[size];
				if (!memory) {
					memory = std::make_unique<std::byte[]>(size);
				}
				level.data = memory.get();
			}
		}

		static inline decltype(&Detour) original{ nullptr };
	};
}

namespace TextureGuard
{
	bool Install()
	{
		const auto error = Hook::Install(reinterpret_cast<void*>(REL::ID(367479).address()), reinterpret_cast<void*>(&CreateTexture::Detour), reinterpret_cast<void**>(&CreateTexture::original));
		if (error) {
			REX::ERROR("could not hook the making of textures: {}", error);
		}
		return !error;
	}

	std::string Status()
	{
		return std::format("textures: {} checked, {} levels with missing data, {} of unknown format", checked.load(), cut.load(), unknown.load());
	}
}
