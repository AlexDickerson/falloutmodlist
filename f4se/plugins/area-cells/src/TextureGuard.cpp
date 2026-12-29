#include "TextureGuard.h"
#include "Hook.h"

// 1.10.163 addresses and layouts, read from the exe. UNVERIFIED in the game.

namespace
{
	std::atomic_uint32_t checked{ 0 };
	std::atomic_uint32_t corrected{ 0 };
	std::atomic_uint32_t odd{ 0 };    // the size of a row fits no level
	std::atomic_uint32_t empty{ 0 };  // no data at all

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

	// Bytes in a row of 4x4 blocks, or 0 for formats without blocks
	std::uint32_t RowOf(std::uint32_t a_format, std::uint32_t a_width)
	{
		const auto blocks = (std::max<std::uint32_t>(a_width, 1) + 3) / 4;
		if ((a_format >= 70 && a_format <= 72) || (a_format >= 79 && a_format <= 81)) {  // BC1 and BC4
			return blocks * 8;
		}
		if ((a_format >= 73 && a_format <= 78) || (a_format >= 82 && a_format <= 84) || (a_format >= 94 && a_format <= 99)) {
			return blocks * 16;
		}
		return 0;
	}

	struct CreateTexture
	{
		static void Detour(void* a_creator, Request* a_request)
		{
			Check(*a_request);
			original(a_creator, a_request);
		}

		static void Check(Request& a_request)
		{
			const auto texture = a_request.texture;
			if (!texture || !a_request.levels || a_request.skipped >= texture->mips || !RowOf(texture->format, texture->width)) {
				return;
			}
			const auto& top = a_request.levels[0];
			if (!top.data) {
				++empty;
				return;
			}
			++checked;
			const auto row = [&](std::uint32_t a_level) { return RowOf(texture->format, texture->width >> a_level); };
			if (top.rowPitch == row(a_request.skipped)) {
				return;
			}
			const auto before = a_request.skipped;
			for (std::uint32_t level = 0; level < texture->mips; ++level) {
				if (top.rowPitch == row(level)) {
					a_request.skipped = level;
					Tell(corrected, a_request, before, "corrected");
					return;
				}
			}
			Tell(odd, a_request, before, "fits no level, left alone");
		}

		static void Tell(std::atomic_uint32_t& a_count, const Request& a_request, std::uint32_t a_before, const char* a_what)
		{
			if (++a_count <= 50) {
				const auto& texture = *a_request.texture;
				REX::INFO("texture {}: {}x{}, {} mips, format {}, row {}, left out {} -> {}, data {}", a_what, texture.width, texture.height, texture.mips, texture.format,
					a_request.levels[0].rowPitch, a_before, a_request.skipped, a_request.levels[0].data);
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
		return std::format("textures: {} checked, {} corrected, {} odd, {} without data", checked.load(), corrected.load(), odd.load(), empty.load());
	}
}
