#include "Bake.h"

// The Windows headers define names that the game library uses too.
#define NOGDI
#ifndef NOMINMAX
#	define NOMINMAX
#endif
#include <Windows.h>

#include <d3d11.h>
#include <wrl/client.h>

#ifdef ERROR
#	undef ERROR
#endif

namespace
{
	using Microsoft::WRL::ComPtr;

	constexpr std::uint32_t LARGEST{ 1024 };  // the panel shows a gun at about this size, with several textures on it

	// Both textures hold colors as they are stored, but a view may turn them into linear light, so undo that.
	constexpr std::string_view SHADER{ R"(
		Texture2D colorTexture : register(t0);
		Texture2D paletteTexture : register(t1);
		SamplerState linearClamp : register(s0);
		cbuffer Settings : register(b0) { float row; float colorIsLinear; float paletteIsLinear; float plain; };

		float3 Stored(float3 a_linear)
		{
			return a_linear <= 0.0031308 ? a_linear * 12.92 : 1.055 * pow(abs(a_linear), 1.0 / 2.4) - 0.055;
		}

		void VS(uint a_id : SV_VertexID, out float4 a_position : SV_Position, out float2 a_uv : TEXCOORD)
		{
			a_uv = float2((a_id << 1) & 2, a_id & 2);
			a_position = float4(a_uv * float2(2, -2) + float2(-1, 1), 0, 1);
		}

		float4 PS(float4 a_position : SV_Position, float2 a_uv : TEXCOORD) : SV_Target
		{
			float4 color = colorTexture.Sample(linearClamp, a_uv);
			if (plain > 0) {
				return float4(colorIsLinear > 0 ? Stored(color.rgb) : color.rgb, color.a);
			}
			float column = colorIsLinear > 0 ? Stored(color.rgb).g : color.g;
			float3 result = paletteTexture.SampleLevel(linearClamp, float2(column, row), 0).rgb;
			return float4(paletteIsLinear > 0 ? Stored(result) : result, color.a);
		}
	)" };

	// While this exists, the game doesn't use the graphics context. The game does the same for its own textures.
	class RendererLock
	{
	public:
		RendererLock() { RE::BSGraphics::Renderer::GetSingleton()->Lock(); }
		~RendererLock() { RE::BSGraphics::Renderer::GetSingleton()->Unlock(); }
		RendererLock(const RendererLock&) = delete;
		RendererLock& operator=(const RendererLock&) = delete;
	};

	RE::NiPointer<RE::NiTexture> LoadTexture(const std::string& a_path)
	{
		// path, load now, result, cube map, sRGB, may be shrunk
		using func_t = void (*)(const char*, bool, RE::NiPointer<RE::NiTexture>&, bool, bool, bool);
		static const REL::Relocation<func_t> func{ REL::ID(1375091) };
		RE::NiPointer<RE::NiTexture>         out;
		func(a_path.c_str(), true, out, false, true, true);
		return out;
	}

	struct View
	{
		RE::NiPointer<RE::NiTexture>     owner;
		ComPtr<ID3D11ShaderResourceView> view;
		D3D11_TEXTURE2D_DESC             size{};
		bool                             linear{ false };
	};

	std::optional<View> OpenTexture(const std::string& a_path)
	{
		View out;
		out.owner = LoadTexture(a_path);
		if (!out.owner || !out.owner->rendererTexture) {
			REX::WARN("colors: the game can't load {}", a_path);
			return std::nullopt;
		}
		// The first member of the game's texture is its view.
		const auto               raw = *reinterpret_cast<IUnknown**>(out.owner->rendererTexture);
		ComPtr<ID3D11Resource>   resource;
		ComPtr<ID3D11Texture2D>  texture;
		if (!raw || FAILED(raw->QueryInterface(IID_PPV_ARGS(&out.view)))) {
			REX::WARN("colors: {} has no picture yet", a_path);
			return std::nullopt;
		}
		out.view->GetResource(&resource);
		if (!resource || FAILED(resource.As(&texture))) {
			REX::WARN("colors: {} isn't a flat picture", a_path);
			return std::nullopt;
		}
		texture->GetDesc(&out.size);

		D3D11_SHADER_RESOURCE_VIEW_DESC desc{};
		out.view->GetDesc(&desc);
		switch (desc.Format) {
		case DXGI_FORMAT_R8G8B8A8_UNORM_SRGB:
		case DXGI_FORMAT_B8G8R8A8_UNORM_SRGB:
		case DXGI_FORMAT_B8G8R8X8_UNORM_SRGB:
		case DXGI_FORMAT_BC1_UNORM_SRGB:
		case DXGI_FORMAT_BC2_UNORM_SRGB:
		case DXGI_FORMAT_BC3_UNORM_SRGB:
		case DXGI_FORMAT_BC7_UNORM_SRGB:
			out.linear = true;
			break;
		default:
			break;
		}
		REX::INFO("colors: {} is {} x {}, format {}", a_path, out.size.Width, out.size.Height, static_cast<int>(desc.Format));
		return out;
	}

	struct Shaders
	{
		ComPtr<ID3D11VertexShader> vertex;
		ComPtr<ID3D11PixelShader>  pixel;
	};

	ComPtr<ID3DBlob> Compile(const char* a_entry, const char* a_target)
	{
		using compile_t = HRESULT(WINAPI*)(LPCVOID, SIZE_T, LPCSTR, const D3D_SHADER_MACRO*, ID3DInclude*, LPCSTR, LPCSTR, UINT, UINT, ID3DBlob**, ID3DBlob**);
		static const auto library = LoadLibraryW(L"d3dcompiler_47.dll");
		static const auto compile = library ? reinterpret_cast<compile_t>(reinterpret_cast<void*>(GetProcAddress(library, "D3DCompile"))) : nullptr;
		ComPtr<ID3DBlob>  code;
		ComPtr<ID3DBlob>  errors;
		if (!compile) {
			REX::WARN("colors: d3dcompiler_47.dll is missing");
		} else if (FAILED(compile(SHADER.data(), SHADER.size(), nullptr, nullptr, nullptr, a_entry, a_target, 0, 0, &code, &errors))) {
			REX::WARN("colors: {}", errors ? static_cast<const char*>(errors->GetBufferPointer()) : "the shader doesn't compile");
			code.Reset();
		}
		return code;
	}

	// Compiled the first time they are needed.
	const Shaders& GetShaders(ID3D11Device& a_device)
	{
		static const Shaders shaders = [&]() {
			Shaders    out;
			const auto vertex = Compile("VS", "vs_5_0");
			const auto pixel = Compile("PS", "ps_5_0");
			if (vertex && pixel) {
				a_device.CreateVertexShader(vertex->GetBufferPointer(), vertex->GetBufferSize(), nullptr, &out.vertex);
				a_device.CreatePixelShader(pixel->GetBufferPointer(), pixel->GetBufferSize(), nullptr, &out.pixel);
			}
			return out;
		}();
		return shaders;
	}

	// Without a palette, the picture keeps its own colors.
	std::optional<Picture> Draw(const std::string& a_color, const std::string* a_palette, float a_row, std::uint32_t a_largest)
	{
		const auto renderer = RE::BSGraphics::GetRendererData();
		const auto device = renderer ? reinterpret_cast<ID3D11Device*>(renderer->device) : nullptr;
		const auto context = renderer ? reinterpret_cast<ID3D11DeviceContext*>(renderer->context) : nullptr;
		if (!device || !context) {
			return std::nullopt;
		}
		const auto color = OpenTexture(a_color);
		const auto palette = a_palette ? OpenTexture(*a_palette) : color;
		if (!color || !palette) {
			return std::nullopt;
		}
		const auto& shaders = GetShaders(*device);
		if (!shaders.vertex || !shaders.pixel) {
			return std::nullopt;
		}

		Picture out{ {}, color->size.Width, color->size.Height };
		while (std::max(out.width, out.height) > a_largest) {
			out.width = std::max(out.width / 2, 1u);
			out.height = std::max(out.height / 2, 1u);
		}

		D3D11_TEXTURE2D_DESC desc{};
		desc.Width = out.width;
		desc.Height = out.height;
		desc.MipLevels = 1;
		desc.ArraySize = 1;
		desc.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
		desc.SampleDesc.Count = 1;
		desc.BindFlags = D3D11_BIND_RENDER_TARGET;
		ComPtr<ID3D11Texture2D>        target;
		ComPtr<ID3D11RenderTargetView> targetView;
		ComPtr<ID3D11Texture2D>        copy;
		if (FAILED(device->CreateTexture2D(&desc, nullptr, &target)) || FAILED(device->CreateRenderTargetView(target.Get(), nullptr, &targetView))) {
			return std::nullopt;
		}
		desc.BindFlags = 0;
		desc.Usage = D3D11_USAGE_STAGING;
		desc.CPUAccessFlags = D3D11_CPU_ACCESS_READ;

		D3D11_SAMPLER_DESC sampling{};
		sampling.Filter = D3D11_FILTER_MIN_MAG_MIP_LINEAR;
		sampling.AddressU = sampling.AddressV = sampling.AddressW = D3D11_TEXTURE_ADDRESS_CLAMP;
		sampling.ComparisonFunc = D3D11_COMPARISON_NEVER;
		sampling.MaxLOD = D3D11_FLOAT32_MAX;
		const std::array<float, 4> values{ a_row, color->linear ? 1.0f : 0.0f, palette->linear ? 1.0f : 0.0f, a_palette ? 0.0f : 1.0f };
		D3D11_BUFFER_DESC          buffer{};
		buffer.ByteWidth = sizeof(values);
		buffer.Usage = D3D11_USAGE_IMMUTABLE;
		buffer.BindFlags = D3D11_BIND_CONSTANT_BUFFER;
		const D3D11_SUBRESOURCE_DATA initial{ values.data(), 0, 0 };
		ComPtr<ID3D11SamplerState>   sampler;
		ComPtr<ID3D11Buffer>         settings;
		ComPtr<ID3D11DeviceContext>  recorder;
		if (FAILED(device->CreateTexture2D(&desc, nullptr, &copy)) || FAILED(device->CreateSamplerState(&sampling, &sampler)) ||
			FAILED(device->CreateBuffer(&buffer, &initial, &settings)) || FAILED(device->CreateDeferredContext(0, &recorder))) {
			REX::WARN("colors: the graphics card refused");
			return std::nullopt;
		}

		// Recorded on a context of our own, so that the game's settings are only touched, and put back, in one call.
		const D3D11_VIEWPORT                           viewport{ 0, 0, static_cast<float>(out.width), static_cast<float>(out.height), 0, 1 };
		const std::array<ID3D11ShaderResourceView*, 2> views{ color->view.Get(), palette->view.Get() };
		recorder->RSSetViewports(1, &viewport);
		recorder->OMSetRenderTargets(1, targetView.GetAddressOf(), nullptr);
		recorder->IASetPrimitiveTopology(D3D11_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
		recorder->VSSetShader(shaders.vertex.Get(), nullptr, 0);
		recorder->PSSetShader(shaders.pixel.Get(), nullptr, 0);
		recorder->PSSetShaderResources(0, static_cast<UINT>(views.size()), views.data());
		recorder->PSSetSamplers(0, 1, sampler.GetAddressOf());
		recorder->PSSetConstantBuffers(0, 1, settings.GetAddressOf());
		recorder->Draw(3, 0);
		recorder->CopyResource(copy.Get(), target.Get());
		ComPtr<ID3D11CommandList> commands;
		if (FAILED(recorder->FinishCommandList(FALSE, &commands))) {
			return std::nullopt;
		}

		const RendererLock lock;
		context->ExecuteCommandList(commands.Get(), TRUE);
		D3D11_MAPPED_SUBRESOURCE mapped{};
		if (FAILED(context->Map(copy.Get(), 0, D3D11_MAP_READ, 0, &mapped))) {
			REX::WARN("colors: the picture can't be read back");
			return std::nullopt;
		}
		const std::size_t line = std::size_t{ out.width } * 4;
		out.pixels.resize(line * out.height);
		for (std::uint32_t y = 0; y < out.height; ++y) {
			std::memcpy(out.pixels.data() + y * line, static_cast<const std::uint8_t*>(mapped.pData) + std::size_t{ y } * mapped.RowPitch, line);
		}
		context->Unmap(copy.Get(), 0);
		return out;
	}
}

std::optional<Picture> BakeColors(const std::string& a_color, const std::string& a_palette, float a_row)
{
	return Draw(a_color, &a_palette, a_row, LARGEST);
}

std::optional<Picture> ReadPicture(const std::string& a_path, std::uint32_t a_largest)
{
	return Draw(a_path, nullptr, 0.0f, a_largest);
}
