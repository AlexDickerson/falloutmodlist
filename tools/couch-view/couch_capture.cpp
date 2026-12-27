// couch_capture <window> <max width, 0 = full> <pictures per second> <JPEG quality>
// Writes the window's pictures to stdout, each as a 4-byte length (little endian) and a JPEG, using
// Windows Graphics Capture. It works on covered windows and never activates or moves them.
// Ends when its stdin closes, when the window closes, or when nobody reads. install.ps1 builds it.
#include <windows.h>
#include <d3d11.h>
#include <wincodec.h>
#include <io.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <thread>
#include <vector>
#include <winrt/Windows.Foundation.h>
#include <winrt/Windows.Foundation.Metadata.h>
#include <winrt/Windows.Graphics.Capture.h>
#include <winrt/Windows.Graphics.DirectX.h>
#include <winrt/Windows.Graphics.DirectX.Direct3D11.h>
#include <windows.graphics.capture.interop.h>
#include <windows.graphics.directx.direct3d11.interop.h>

using namespace winrt;
using namespace winrt::Windows::Graphics;
using namespace winrt::Windows::Graphics::Capture;
using namespace winrt::Windows::Graphics::DirectX;
using namespace winrt::Windows::Graphics::DirectX::Direct3D11;
using winrt::Windows::Foundation::Metadata::ApiInformation;
using ::Windows::Graphics::DirectX::Direct3D11::IDirect3DDxgiInterfaceAccess;

static std::vector<BYTE> jpeg(IWICImagingFactory* wic, BYTE* pixels, UINT width, UINT height, UINT pitch, UINT limit, float quality)
{
    com_ptr<IWICBitmap> bitmap;
    check_hresult(wic->CreateBitmapFromMemory(width, height, GUID_WICPixelFormat32bppBGR, pitch, pitch * height, pixels, bitmap.put()));
    com_ptr<IWICBitmapSource> source = bitmap;
    UINT w = width, h = height;
    if (limit && width > limit) {
        w = limit;
        h = height * limit / width;
        if (!h) h = 1;
        com_ptr<IWICBitmapScaler> scaler;
        check_hresult(wic->CreateBitmapScaler(scaler.put()));
        check_hresult(scaler->Initialize(source.get(), w, h, WICBitmapInterpolationModeFant));
        source = scaler;
    }
    com_ptr<IStream> stream;
    check_hresult(CreateStreamOnHGlobal(nullptr, TRUE, stream.put()));
    com_ptr<IWICBitmapEncoder> encoder;
    check_hresult(wic->CreateEncoder(GUID_ContainerFormatJpeg, nullptr, encoder.put()));
    check_hresult(encoder->Initialize(stream.get(), WICBitmapEncoderNoCache));
    com_ptr<IWICBitmapFrameEncode> frame;
    com_ptr<IPropertyBag2> options;
    check_hresult(encoder->CreateNewFrame(frame.put(), options.put()));
    PROPBAG2 name{};
    name.pstrName = const_cast<LPOLESTR>(L"ImageQuality");
    VARIANT value{};
    value.vt = VT_R4;
    value.fltVal = quality;
    check_hresult(options->Write(1, &name, &value));
    check_hresult(frame->Initialize(options.get()));
    check_hresult(frame->SetSize(w, h));
    WICPixelFormatGUID format = GUID_WICPixelFormat24bppBGR;
    check_hresult(frame->SetPixelFormat(&format));
    check_hresult(frame->WriteSource(source.get(), nullptr));    // converts to the frame's format
    check_hresult(frame->Commit());
    check_hresult(encoder->Commit());

    ULARGE_INTEGER length{};
    check_hresult(stream->Seek({}, STREAM_SEEK_CUR, &length));
    HGLOBAL memory{};
    check_hresult(GetHGlobalFromStream(stream.get(), &memory));
    BYTE* start = static_cast<BYTE*>(GlobalLock(memory));
    std::vector<BYTE> out(start, start + length.QuadPart);
    GlobalUnlock(memory);
    return out;
}

static void run(HWND window, UINT limit, int fps, float quality)
{
    com_ptr<ID3D11Device> device;
    com_ptr<ID3D11DeviceContext> context;
    check_hresult(D3D11CreateDevice(nullptr, D3D_DRIVER_TYPE_HARDWARE, nullptr, D3D11_CREATE_DEVICE_BGRA_SUPPORT,
                                    nullptr, 0, D3D11_SDK_VERSION, device.put(), nullptr, context.put()));
    com_ptr<::IInspectable> inspectable;
    check_hresult(CreateDirect3D11DeviceFromDXGIDevice(device.as<IDXGIDevice>().get(), inspectable.put()));
    IDirect3DDevice shared = inspectable.as<IDirect3DDevice>();

    GraphicsCaptureItem item{ nullptr };
    auto interop = get_activation_factory<GraphicsCaptureItem, IGraphicsCaptureItemInterop>();
    check_hresult(interop->CreateForWindow(window, guid_of<GraphicsCaptureItem>(), put_abi(item)));

    handle arrived{ CreateEventW(nullptr, FALSE, FALSE, nullptr) };
    handle closed{ CreateEventW(nullptr, TRUE, FALSE, nullptr) };
    item.Closed([&](auto&&, auto&&) { SetEvent(closed.get()); });
    SizeInt32 size = item.Size();
    auto pool = Direct3D11CaptureFramePool::CreateFreeThreaded(shared, DirectXPixelFormat::B8G8R8A8UIntNormalized, 2, size);
    pool.FrameArrived([&](auto&&, auto&&) { SetEvent(arrived.get()); });
    auto session = pool.CreateCaptureSession(item);

    // Newer settings, each left at its default where Windows doesn't have it.
    const wchar_t* type = L"Windows.Graphics.Capture.GraphicsCaptureSession";
    if (ApiInformation::IsPropertyPresent(type, L"IsCursorCaptureEnabled")) session.IsCursorCaptureEnabled(false);
    try { if (ApiInformation::IsPropertyPresent(type, L"IsBorderRequired")) session.IsBorderRequired(false); }
    catch (hresult_error const&) {}
    bool paced = false;     // Windows itself holds the frames back to our rate
    try {
        if (ApiInformation::IsPropertyPresent(type, L"MinUpdateInterval")) {
            session.MinUpdateInterval(std::chrono::microseconds(900000 / fps));
            paced = true;
        }
    } catch (hresult_error const&) {}
    session.StartCapture();

    auto wic = create_instance<IWICImagingFactory>(CLSID_WICImagingFactory);
    com_ptr<ID3D11Texture2D> staging;
    LARGE_INTEGER frequency, now;
    QueryPerformanceFrequency(&frequency);
    long long period = frequency.QuadPart / fps, next = 0;
    HANDLE events[] = { closed.get(), arrived.get() };
    for (;;) {
        DWORD woke = WaitForMultipleObjects(2, events, FALSE, 1000);
        if (woke == WAIT_OBJECT_0 || !IsWindow(window)) return;
        auto frame = pool.TryGetNextFrame();
        if (!frame) continue;
        for (auto newer = pool.TryGetNextFrame(); newer; newer = pool.TryGetNextFrame()) frame = newer;
        QueryPerformanceCounter(&now);
        if (!paced && now.QuadPart < next - period / 8) continue;
        next = (next + period > now.QuadPart) ? next + period : now.QuadPart + period;

        SizeInt32 content = frame.ContentSize();
        auto access = frame.Surface().as<IDirect3DDxgiInterfaceAccess>();
        com_ptr<ID3D11Texture2D> texture;
        check_hresult(access->GetInterface(guid_of<ID3D11Texture2D>(), texture.put_void()));
        D3D11_TEXTURE2D_DESC have{};
        texture->GetDesc(&have);
        D3D11_TEXTURE2D_DESC want{};
        if (staging) staging->GetDesc(&want);
        if (!staging || want.Width != have.Width || want.Height != have.Height) {
            want = have;
            want.Usage = D3D11_USAGE_STAGING;
            want.BindFlags = 0;
            want.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
            want.MiscFlags = 0;
            staging = nullptr;
            check_hresult(device->CreateTexture2D(&want, nullptr, staging.put()));
        }
        context->CopyResource(staging.get(), texture.get());
        D3D11_MAPPED_SUBRESOURCE mapped{};
        check_hresult(context->Map(staging.get(), 0, D3D11_MAP_READ, 0, &mapped));
        UINT width = min((UINT)content.Width, have.Width), height = min((UINT)content.Height, have.Height);
        std::vector<BYTE> picture;
        if (width && height) picture = jpeg(wic.get(), static_cast<BYTE*>(mapped.pData), width, height, mapped.RowPitch, limit, quality);
        context->Unmap(staging.get(), 0);
        if (!picture.empty()) {
            UINT32 length = (UINT32)picture.size();
            if (fwrite(&length, 4, 1, stdout) != 1 || fwrite(picture.data(), 1, length, stdout) != length || fflush(stdout)) return;
        }
        if (content.Width != size.Width || content.Height != size.Height) {     // the window changed size
            size = content;
            frame = nullptr;
            pool.Recreate(shared, DirectXPixelFormat::B8G8R8A8UIntNormalized, 2, size);
        }
    }
}

int main(int argc, char** argv)
{
    if (argc != 5) {
        fputs("usage: couch_capture <window> <max width> <pictures per second> <quality>\n", stderr);
        return 2;
    }
    SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
    _setmode(_fileno(stdout), _O_BINARY);
    std::thread([] {
        char c;
        DWORD read;
        while (ReadFile(GetStdHandle(STD_INPUT_HANDLE), &c, 1, &read, nullptr) && read) {}
        ExitProcess(0);
    }).detach();
    try {
        init_apartment();
        int fps = atoi(argv[3]);
        run(reinterpret_cast<HWND>(static_cast<uintptr_t>(strtoull(argv[1], nullptr, 10))), (UINT)atoi(argv[2]),
            fps > 0 ? fps : 15, atoi(argv[4]) / 100.0f);
    } catch (hresult_error const& error) {
        fprintf(stderr, "0x%08X %ls\n", (unsigned)error.code().value, error.message().c_str());
        return 1;
    }
    return 0;
}
