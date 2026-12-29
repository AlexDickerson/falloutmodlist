#include "WaterCapture.h"

// 1.10.163 addresses, read from the exe. The layouts are only read, never written.

namespace
{
	namespace D3D = REX::W32;

	constexpr std::uint32_t DRAWS{ 60 };
	constexpr auto          TIME = std::chrono::milliseconds{ 250 };

	std::atomic_uint32_t                               capture{ 0 };
	std::atomic_uint32_t                               left{ 0 };
	std::atomic<std::chrono::steady_clock::time_point> until{};

	template <class T>
	T At(const void* a_base, std::size_t a_offset)
	{
		T value;
		std::memcpy(&value, static_cast<const std::byte*>(a_base) + a_offset, sizeof(T));
		return value;
	}

	std::string Floats(const void* a_data, std::size_t a_count)
	{
		std::string text;
		for (std::size_t i = 0; i < a_count; ++i) {
			text += std::format("{}{:.6g}", i ? " " : "", At<float>(a_data, i * 4));
		}
		return text;
	}

	// What is in a constant buffer, by way of a copy that can be read
	std::string Contents(D3D::ID3D11Device* a_device, D3D::ID3D11DeviceContext* a_context, D3D::ID3D11Buffer* a_buffer)
	{
		D3D::D3D11_BUFFER_DESC about{};
		a_buffer->GetDesc(&about);
		about.usage = D3D::D3D11_USAGE_STAGING;
		about.bindFlags = 0;
		about.cpuAccessFlags = D3D::D3D11_CPU_ACCESS_READ;
		about.miscFlags = 0;
		about.structureByteStride = 0;
		D3D::ID3D11Buffer* copy{ nullptr };
		if (a_device->CreateBuffer(&about, nullptr, &copy) < 0 || !copy) {
			return "no copy";
		}
		a_context->CopyResource(copy, a_buffer);
		std::string                   text{ "not readable" };
		D3D::D3D11_MAPPED_SUBRESOURCE mapped{};
		if (a_context->Map(copy, 0, D3D::D3D11_MAP_READ, 0, &mapped) >= 0) {
			text = Floats(mapped.data, std::min<std::size_t>(about.byteWidth / 4, 192));
			a_context->Unmap(copy, 0);
		}
		copy->Release();
		return text;
	}

	// Size and format, and for uncompressed color textures the raw bytes of nine points
	std::string Picture(D3D::ID3D11Device* a_device, D3D::ID3D11DeviceContext* a_context, D3D::ID3D11ShaderResourceView* a_view)
	{
		D3D::ID3D11Resource* resource{ nullptr };
		a_view->GetResource(&resource);
		if (!resource) {
			return "nothing";
		}
		std::string                  text{ "not a flat picture" };
		D3D::D3D11_RESOURCE_DIMENSION kind{};
		resource->GetType(&kind);
		if (kind == D3D::D3D11_RESOURCE_DIMENSION_TEXTURE2D) {
			D3D::D3D11_TEXTURE2D_DESC about{};
			static_cast<D3D::ID3D11Texture2D*>(resource)->GetDesc(&about);
			const auto format = static_cast<std::uint32_t>(about.format);
			text = std::format("{}x{} mips {} layers {} format {}", about.width, about.height, about.mipLevels, about.arraySize, format);
			const bool compressed = (format >= 70 && format <= 84) || format >= 94;
			const bool depth = (about.bindFlags & 0x40) != 0;  // D3D11_BIND_DEPTH_STENCIL
			if (!compressed && !depth && about.sampleDesc.count == 1) {
				auto small = about;
				small.width = small.height = 3;
				small.mipLevels = small.arraySize = 1;
				small.usage = D3D::D3D11_USAGE_STAGING;
				small.bindFlags = 0;
				small.cpuAccessFlags = D3D::D3D11_CPU_ACCESS_READ;
				small.miscFlags = 0;
				D3D::ID3D11Texture2D* copy{ nullptr };
				if (a_device->CreateTexture2D(&small, nullptr, &copy) >= 0 && copy) {
					for (std::uint32_t i = 0; i < 9; ++i) {
						const auto           x = about.width * (1 + 2 * (i % 3)) / 6;
						const auto           y = about.height * (1 + 2 * (i / 3)) / 6;
						const D3D::D3D11_BOX box{ x, y, 0, x + 1, y + 1, 1 };
						a_context->CopySubresourceRegion(copy, 0, i % 3, i / 3, 0, resource, 0, &box);
					}
					D3D::D3D11_MAPPED_SUBRESOURCE mapped{};
					if (a_context->Map(copy, 0, D3D::D3D11_MAP_READ, 0, &mapped) >= 0) {
						const std::size_t size = format <= 4 ? 16 : format <= 8 ? 12 : format <= 22 ? 8 : format <= 47 || format >= 85 ? 4 : format <= 59 ? 2 : 1;
						for (std::uint32_t y = 0; y < 3; ++y) {
							for (std::size_t x = 0; x < 3; ++x) {
								text += " ";
								for (std::size_t b = 0; b < size; ++b) {
									text += std::format("{:02x}", At<std::uint8_t>(mapped.data, y * mapped.rowPitch + x * size + b));
								}
							}
						}
						a_context->Unmap(copy, 0);
					}
					copy->Release();
				}
			}
		}
		resource->Release();
		return text;
	}

	void Record(const void* a_shader, const RE::BSRenderPass* a_pass)
	{
		static REL::Relocation<std::uint32_t*> threadIndex{ REL::ID(842564) };
		static REL::Relocation<std::byte**>    mainContext{ REL::ID(33539) };
		static REL::Relocation<std::byte*>     common{ REL::ID(664149) };  // colors for all water, 72 bytes
		static REL::Relocation<std::byte*>     scale{ REL::ID(15174) };    // what colors are multiplied by

		const auto head = std::format("water {}/{}", capture.load(), left.load());
		const auto geometry = a_pass->geometry;
		const auto property = At<const std::byte*>(a_pass, 0x10);
		const auto material = At<const std::byte*>(property, 0x58);
		const auto place = geometry ? geometry->world.translate : RE::NiPoint3{};
		REX::INFO("{} name {} at {:.0f},{:.0f},{:.0f} scale {:g} technique {:08X}/{:08X} flags {:08X} extra {:08X} lights {} property {} material {}", head,
			geometry ? geometry->name.c_str() : "none", place.x, place.y, place.z, geometry ? geometry->world.scale : 0.0f, a_pass->passEnum, At<std::uint32_t>(a_shader, 0x11C),
			At<std::uint32_t>(property, 0x70), At<std::uint32_t>(property, 0x74), At<std::uint8_t>(a_pass, 0x50), static_cast<const void*>(property), static_cast<const void*>(material));
		REX::INFO("{} property floats {}", head, Floats(property + 0x70, 24));
		if (material) {
			REX::INFO("{} material {}", head, Floats(material + 0x58, 67));
		}
		REX::INFO("{} common {} scale {}", head, Floats(common.get(), 18), Floats(scale.get(), 4));

		const auto thread = reinterpret_cast<std::byte**>(__readgsqword(0x58))[*threadIndex];
		const auto context = *reinterpret_cast<D3D::ID3D11DeviceContext**>(thread + 0xB18);
		auto       state = *reinterpret_cast<std::byte**>(thread + 0xB20);
		if (!state) {
			state = *mainContext;
		}
		state += 0x1B70;
		std::string modes;
		for (std::size_t i = 0; i < 0x110; i += 4) {
			modes += std::format("{:X} ", At<std::uint32_t>(state, i));
		}
		REX::INFO("{} modes {}", head, modes);
		if (!context || context->GetType() != D3D::D3D11_DEVICE_CONTEXT_IMMEDIATE) {
			REX::INFO("{} is drawn later, so its buffers can't be read", head);
			return;
		}
		D3D::ID3D11Device* device{ nullptr };
		context->GetDevice(&device);
		if (!device) {
			return;
		}
		std::array<D3D::ID3D11Buffer*, 14> buffers{};
		context->PSGetConstantBuffers(0, static_cast<std::uint32_t>(buffers.size()), buffers.data());
		for (std::size_t i = 0; i < buffers.size(); ++i) {
			if (buffers[i]) {
				REX::INFO("{} constants {}: {}", head, i, Contents(device, context, buffers[i]));
				buffers[i]->Release();
			}
		}
		for (std::size_t i = 0; i < 16; ++i) {
			if (const auto view = At<D3D::ID3D11ShaderResourceView*>(state, 0x3E0 + 8 * i)) {
				REX::INFO("{} texture {} {}: {}", head, i, static_cast<const void*>(view), Picture(device, context, view));
			}
		}
		device->Release();
	}

	struct SetupGeometry
	{
		static void Detour(RE::BSShader* a_shader, RE::BSRenderPass* a_pass)
		{
			original(a_shader, a_pass);
			if (left == 0) {
				return;
			}
			if (std::chrono::steady_clock::now() > until.load()) {
				left = 0;
				return;
			}
			Record(a_shader, a_pass);
			--left;
		}
		static inline REL::Relocation<decltype(&Detour)> original;
	};
}

namespace WaterCapture
{
	void Install()
	{
		REL::Relocation<std::uintptr_t> shader{ REL::ID(149827) };  // BSWaterShader
		SetupGeometry::original = shader.write_vfunc(0x7, SetupGeometry::Detour);
	}

	std::uint32_t Start()
	{
		const auto number = ++capture;
		until = std::chrono::steady_clock::now() + TIME;
		left = DRAWS;
		return number;
	}
}
