#include "System.h"

#define NOGDI
#ifndef NOMINMAX
#	define NOMINMAX
#endif
#include <Windows.h>

#include <d3d11.h>
#include <dxgi.h>
#include <intrin.h>
#include <wincodec.h>
#include <wrl/client.h>

#include <atomic>
#include <cstring>
#include <format>

#ifdef ERROR
#	undef ERROR
#endif

namespace
{
	using Microsoft::WRL::ComPtr;

	std::string Utf8(const wchar_t* a_text)
	{
		const int size = a_text ? WideCharToMultiByte(CP_UTF8, 0, a_text, -1, nullptr, 0, nullptr, nullptr) : 0;
		if (size <= 1) {
			return {};
		}
		std::string out(static_cast<std::size_t>(size), '\0');
		WideCharToMultiByte(CP_UTF8, 0, a_text, -1, out.data(), size, nullptr, nullptr);
		out.pop_back();
		return out;
	}

	using Present_t = HRESULT(STDMETHODCALLTYPE*)(IDXGISwapChain*, UINT, UINT);

	Present_t                                 original{ nullptr };
	std::atomic<IDXGISwapChain*>              watched{ nullptr };
	std::atomic<void (*)(System::Picture)>    wanted{ nullptr };

	System::Picture Read(IDXGISwapChain& a_chain)
	{
		ComPtr<ID3D11Texture2D> back;
		if (FAILED(a_chain.GetBuffer(0, IID_PPV_ARGS(&back)))) {
			return {};
		}
		ComPtr<ID3D11Device>        device;
		ComPtr<ID3D11DeviceContext> context;
		back->GetDevice(&device);
		device->GetImmediateContext(&context);

		D3D11_TEXTURE2D_DESC desc{};
		back->GetDesc(&desc);
		const bool red = desc.Format == DXGI_FORMAT_R8G8B8A8_UNORM || desc.Format == DXGI_FORMAT_R8G8B8A8_UNORM_SRGB;
		const bool blue = desc.Format == DXGI_FORMAT_B8G8R8A8_UNORM || desc.Format == DXGI_FORMAT_B8G8R8A8_UNORM_SRGB;
		const bool ten = desc.Format == DXGI_FORMAT_R10G10B10A2_UNORM;
		if (!red && !blue && !ten) {
			return {};  // such as HDR
		}

		ComPtr<ID3D11Texture2D> single = back;
		if (desc.SampleDesc.Count > 1) {
			auto resolved = desc;
			resolved.SampleDesc = { 1, 0 };
			resolved.BindFlags = 0;
			resolved.MiscFlags = 0;
			if (FAILED(device->CreateTexture2D(&resolved, nullptr, single.ReleaseAndGetAddressOf()))) {
				return {};
			}
			context->ResolveSubresource(single.Get(), 0, back.Get(), 0, desc.Format);
		}

		auto copying = desc;
		copying.SampleDesc = { 1, 0 };
		copying.Usage = D3D11_USAGE_STAGING;
		copying.BindFlags = 0;
		copying.MiscFlags = 0;
		copying.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
		ComPtr<ID3D11Texture2D> copy;
		if (FAILED(device->CreateTexture2D(&copying, nullptr, &copy))) {
			return {};
		}
		context->CopyResource(copy.Get(), single.Get());
		D3D11_MAPPED_SUBRESOURCE mapped{};
		if (FAILED(context->Map(copy.Get(), 0, D3D11_MAP_READ, 0, &mapped))) {
			return {};
		}
		System::Picture out{ desc.Width, desc.Height, {} };
		out.pixels.resize(std::size_t{ desc.Width } * desc.Height * 3);
		auto to = out.pixels.data();
		for (std::uint32_t y = 0; y < desc.Height; ++y) {
			const auto row = static_cast<const std::uint8_t*>(mapped.pData) + std::size_t{ y } * mapped.RowPitch;
			for (std::uint32_t x = 0; x < desc.Width; ++x, to += 3) {
				const auto from = row + std::size_t{ x } * 4;
				if (ten) {
					std::uint32_t value;
					std::memcpy(&value, from, 4);
					to[0] = static_cast<std::uint8_t>((value >> 22) & 0xFF);
					to[1] = static_cast<std::uint8_t>((value >> 12) & 0xFF);
					to[2] = static_cast<std::uint8_t>((value >> 2) & 0xFF);
				} else {
					to[0] = from[red ? 2 : 0];
					to[1] = from[1];
					to[2] = from[red ? 0 : 2];
				}
			}
		}
		context->Unmap(copy.Get(), 0);
		return out;
	}

	// Before the frame is shown, its picture is complete. After, it may be gone.
	HRESULT STDMETHODCALLTYPE Present(IDXGISwapChain* a_chain, UINT a_interval, UINT a_flags)
	{
		if (a_chain == watched && !(a_flags & DXGI_PRESENT_TEST)) {
			if (const auto taken = wanted.exchange(nullptr)) {
				taken(Read(*a_chain));
			}
		}
		return original(a_chain, a_interval, a_flags);
	}

	bool Watch(IDXGISwapChain* a_chain)
	{
		if (original) {
			return a_chain == watched;
		}
		auto** const table = *reinterpret_cast<void***>(a_chain);
		constexpr int slot = 8;  // IDXGISwapChain::Present
		DWORD         before = 0;
		if (!VirtualProtect(&table[slot], sizeof(void*), PAGE_EXECUTE_READWRITE, &before)) {
			return false;
		}
		watched = a_chain;
		original = reinterpret_cast<Present_t>(table[slot]);
		table[slot] = reinterpret_cast<void*>(&Present);
		VirtualProtect(&table[slot], sizeof(void*), before, &before);
		return true;
	}

	bool Encode(const System::Picture& a_picture, std::vector<std::uint8_t>& a_out)
	{
		ComPtr<IWICImagingFactory>    factory;
		ComPtr<IStream>               stream;
		ComPtr<IWICBitmapEncoder>     encoder;
		ComPtr<IWICBitmapFrameEncode> frame;
		auto                          format = GUID_WICPixelFormat24bppBGR;
		HGLOBAL                       memory{ nullptr };
		STATSTG                       size{};
		auto                          pixels = a_picture.pixels;  // WIC wants them writable
		if (FAILED(CoCreateInstance(CLSID_WICImagingFactory, nullptr, CLSCTX_INPROC_SERVER, IID_PPV_ARGS(&factory))) ||
			FAILED(CreateStreamOnHGlobal(nullptr, TRUE, &stream)) ||
			FAILED(factory->CreateEncoder(GUID_ContainerFormatJpeg, nullptr, &encoder)) ||
			FAILED(encoder->Initialize(stream.Get(), WICBitmapEncoderNoCache)) ||
			FAILED(encoder->CreateNewFrame(&frame, nullptr)) ||
			FAILED(frame->Initialize(nullptr)) ||
			FAILED(frame->SetSize(a_picture.width, a_picture.height)) ||
			FAILED(frame->SetPixelFormat(&format)) || format != GUID_WICPixelFormat24bppBGR ||
			FAILED(frame->WritePixels(a_picture.height, a_picture.width * 3, static_cast<UINT>(pixels.size()), pixels.data())) ||
			FAILED(frame->Commit()) ||
			FAILED(encoder->Commit()) ||
			FAILED(stream->Stat(&size, STATFLAG_NONAME)) ||
			FAILED(GetHGlobalFromStream(stream.Get(), &memory))) {
			return false;
		}
		if (const auto data = static_cast<const std::uint8_t*>(GlobalLock(memory))) {
			a_out.assign(data, data + size.cbSize.QuadPart);
			GlobalUnlock(memory);
		}
		return true;
	}

	std::string Processor()
	{
		int  parts[4]{};
		char name[49]{};
		for (int i = 0; i < 3; ++i) {
			__cpuid(parts, 0x80000002 + i);
			std::memcpy(name + i * 16, parts, 16);
		}
		return name;
	}
}

namespace System
{
	Clean::Names Names()
	{
		Clean::Names names;
		wchar_t      profile[MAX_PATH]{};
		if (const auto length = GetEnvironmentVariableW(L"USERPROFILE", profile, MAX_PATH); length > 0 && length < MAX_PATH) {
			names.profile = Utf8(profile);
		}
		wchar_t text[257]{};
		DWORD   size = 257;
		if (GetUserNameW(text, &size)) {
			names.user = Utf8(text);
		}
		size = 257;
		if (GetComputerNameW(text, &size)) {
			names.computer = Utf8(text);
		}
		return names;
	}

	std::chrono::seconds Running()
	{
		FILETIME created{}, exited{}, kernel{}, user{}, now{};
		if (!GetProcessTimes(GetCurrentProcess(), &created, &exited, &kernel, &user)) {
			return std::chrono::hours{ 12 };
		}
		GetSystemTimeAsFileTime(&now);
		const auto count = [](const FILETIME& a_time) { return (std::uint64_t{ a_time.dwHighDateTime } << 32) | a_time.dwLowDateTime; };
		return std::chrono::seconds{ (count(now) - count(created)) / 10'000'000 + 1 };
	}

	std::string Machine(void* a_swapChain)
	{
		std::string out;

		// The usual call for the version lies to programs that don't ask for newer Windows.
		using Version_t = LONG(WINAPI*)(RTL_OSVERSIONINFOW*);
		const auto        library = GetModuleHandleW(L"ntdll.dll");
		const auto        get = library ? reinterpret_cast<Version_t>(GetProcAddress(library, "RtlGetVersion")) : nullptr;
		RTL_OSVERSIONINFOW version{};
		version.dwOSVersionInfoSize = sizeof(version);
		if (get && get(&version) == 0) {
			out += std::format("Windows {}.{}.{}\n", version.dwMajorVersion, version.dwMinorVersion, version.dwBuildNumber);
		}
		out += std::format("Processor: {}\n", Processor());
		MEMORYSTATUSEX memory{};
		memory.dwLength = sizeof(memory);
		if (GlobalMemoryStatusEx(&memory)) {
			out += std::format("Memory: {:.1f} GB, {:.1f} GB free\n", memory.ullTotalPhys / 1073741824.0, memory.ullAvailPhys / 1073741824.0);
		}
		if (const auto chain = static_cast<IDXGISwapChain*>(a_swapChain)) {
			ComPtr<IDXGIDevice>  device;
			ComPtr<IDXGIAdapter> adapter;
			DXGI_ADAPTER_DESC    card{};
			if (SUCCEEDED(chain->GetDevice(IID_PPV_ARGS(&device))) && SUCCEEDED(device->GetAdapter(&adapter)) && SUCCEEDED(adapter->GetDesc(&card))) {
				out += std::format("Graphics: {}, {:.1f} GB\n", Utf8(card.Description), card.DedicatedVideoMemory / 1073741824.0);
			}
			DXGI_SWAP_CHAIN_DESC screen{};
			if (SUCCEEDED(chain->GetDesc(&screen))) {
				out += std::format("Picture: {}x{}\n", screen.BufferDesc.Width, screen.BufferDesc.Height);
			}
		}
		return out;
	}

	bool TakeFrame(void* a_swapChain, void (*a_taken)(Picture))
	{
		if (!a_swapChain || !Watch(static_cast<IDXGISwapChain*>(a_swapChain))) {
			return false;
		}
		wanted = a_taken;
		return true;
	}

	std::vector<std::uint8_t> Jpeg(const Picture& a_picture)
	{
		std::vector<std::uint8_t> out;
		if (a_picture.pixels.empty()) {
			return out;
		}
		// The thread may have this set up already, in either way. Every success has to be paired.
		const auto ready = CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED);
		if (!Encode(a_picture, out)) {
			out.clear();
		}
		if (SUCCEEDED(ready)) {
			CoUninitialize();
		}
		return out;
	}
}
