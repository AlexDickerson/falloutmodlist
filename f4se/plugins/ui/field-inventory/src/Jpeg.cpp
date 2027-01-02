#include "Jpeg.h"

// The Windows headers define names that the game library uses too.
#define NOGDI
#ifndef NOMINMAX
#	define NOMINMAX
#endif
#include <Windows.h>

#include <objbase.h>
#include <wincodec.h>
#include <wrl/client.h>

#ifdef ERROR
#	undef ERROR
#endif

namespace
{
	using Microsoft::WRL::ComPtr;

	std::vector<std::uint8_t> Encode(std::vector<std::uint8_t>& a_pixels, std::uint32_t a_width, std::uint32_t a_height)
	{
		ComPtr<IWICImagingFactory>    factory;
		ComPtr<IStream>               stream;
		ComPtr<IWICBitmapEncoder>     encoder;
		ComPtr<IWICBitmapFrameEncode> frame;
		auto                          format = GUID_WICPixelFormat24bppBGR;
		HGLOBAL                       memory{ nullptr };
		STATSTG                       size{};
		if (FAILED(CoCreateInstance(CLSID_WICImagingFactory, nullptr, CLSCTX_INPROC_SERVER, IID_PPV_ARGS(&factory))) ||
			FAILED(CreateStreamOnHGlobal(nullptr, TRUE, &stream)) ||
			FAILED(factory->CreateEncoder(GUID_ContainerFormatJpeg, nullptr, &encoder)) ||
			FAILED(encoder->Initialize(stream.Get(), WICBitmapEncoderNoCache)) ||
			FAILED(encoder->CreateNewFrame(&frame, nullptr)) ||
			FAILED(frame->Initialize(nullptr)) ||
			FAILED(frame->SetSize(a_width, a_height)) ||
			FAILED(frame->SetPixelFormat(&format)) || format != GUID_WICPixelFormat24bppBGR ||
			FAILED(frame->WritePixels(a_height, a_width * 3, static_cast<UINT>(a_pixels.size()), a_pixels.data())) ||
			FAILED(frame->Commit()) ||
			FAILED(encoder->Commit()) ||
			FAILED(stream->Stat(&size, STATFLAG_NONAME)) ||
			FAILED(GetHGlobalFromStream(stream.Get(), &memory))) {
			return {};
		}
		std::vector<std::uint8_t> out;
		if (const auto data = static_cast<const std::uint8_t*>(GlobalLock(memory))) {
			out.assign(data, data + size.cbSize.QuadPart);
			GlobalUnlock(memory);
		}
		return out;
	}
}

std::vector<std::uint8_t> WriteJpeg(const Picture& a_picture, std::uint8_t a_red, std::uint8_t a_green, std::uint8_t a_blue)
{
	const std::size_t count = std::size_t{ a_picture.width } * a_picture.height;
	if (count == 0 || a_picture.pixels.size() != count * 4) {
		return {};
	}
	std::vector<std::uint8_t> pixels(count * 3);
	for (std::size_t i = 0; i < count; ++i) {
		const auto*         from = a_picture.pixels.data() + i * 4;
		const std::uint32_t light = (from[0] * 54u + from[1] * 183u + from[2] * 19u) >> 8;
		pixels[i * 3 + 0] = static_cast<std::uint8_t>(light * a_blue / 255);
		pixels[i * 3 + 1] = static_cast<std::uint8_t>(light * a_green / 255);
		pixels[i * 3 + 2] = static_cast<std::uint8_t>(light * a_red / 255);
	}
	// The thread may have this set up already, in either way. Both do, and every success has to be paired.
	const auto ready = CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED);
	auto       out = Encode(pixels, a_picture.width, a_picture.height);
	if (SUCCEEDED(ready)) {
		CoUninitialize();
	}
	return out;
}
