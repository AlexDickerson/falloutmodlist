#pragma once

#include <windows.h>
#include <audioclient.h>
#include <audioclientactivationparams.h>
#include <mmdeviceapi.h>
#include <wrl.h>
#include <span>

namespace live {
using Microsoft::WRL::ComPtr;

inline void check(HRESULT hr)
{
    if (FAILED(hr)) throw hr;
}

struct Event {
    HANDLE handle = CreateEventW(nullptr, FALSE, FALSE, nullptr);
    ~Event() { CloseHandle(handle); }
};

struct Activation final : Microsoft::WRL::RuntimeClass<
    Microsoft::WRL::RuntimeClassFlags<Microsoft::WRL::ClassicCom>,
    IActivateAudioInterfaceCompletionHandler, Microsoft::WRL::FtmBase> {
    Event done;
    HRESULT status = E_FAIL;
    ComPtr<IUnknown> result;
    AUDIOCLIENT_ACTIVATION_PARAMS params{};

    HRESULT STDMETHODCALLTYPE ActivateCompleted(IActivateAudioInterfaceAsyncOperation* op) override
    {
        auto hr = op->GetActivateResult(&status, &result);
        if (FAILED(hr)) status = hr;
        SetEvent(done.handle);
        return S_OK;
    }
};

inline WAVEFORMATEX stereo()
{
    return { WAVE_FORMAT_PCM, 2, 48000, 192000, 4, 16, 0 };
}

class Capture {
    Event ready;
    ComPtr<IAudioClient> client;
    ComPtr<IAudioCaptureClient> input;
public:
    explicit Capture(DWORD pid)
    {
        auto a = Microsoft::WRL::Make<Activation>();
        if (!a || !pid || !ready.handle || !a->done.handle) throw E_FAIL;
        a->params.ActivationType = AUDIOCLIENT_ACTIVATION_TYPE_PROCESS_LOOPBACK;
        a->params.ProcessLoopbackParams = { pid, PROCESS_LOOPBACK_MODE_INCLUDE_TARGET_PROCESS_TREE };
        PROPVARIANT value{};
        value.vt = VT_BLOB;
        value.blob = { sizeof(a->params), reinterpret_cast<BYTE*>(&a->params) };
        ComPtr<IActivateAudioInterfaceAsyncOperation> op;
        check(ActivateAudioInterfaceAsync(VIRTUAL_AUDIO_DEVICE_PROCESS_LOOPBACK, __uuidof(IAudioClient),
            &value, a.Get(), &op));
        if (WaitForSingleObject(a->done.handle, 5000) != WAIT_OBJECT_0) throw E_FAIL;
        check(a->status);
        if (!a->result) throw E_FAIL;
        check(a->result.As(&client));
        auto fmt = stereo();
        check(client->Initialize(AUDCLNT_SHAREMODE_SHARED, AUDCLNT_STREAMFLAGS_LOOPBACK |
            AUDCLNT_STREAMFLAGS_EVENTCALLBACK | AUDCLNT_STREAMFLAGS_AUTOCONVERTPCM,
            0, 0, &fmt, nullptr));
        check(client->SetEventHandle(ready.handle));
        check(client->GetService(IID_PPV_ARGS(&input)));
        check(client->Start());
    }

    ~Capture() { if (client) client->Stop(); }

    template<class F>
    void poll(DWORD ms, F consume)
    {
        WaitForSingleObject(ready.handle, ms);
        for (int i = 0; i < 32; ++i) {
            UINT32 count{};
            check(input->GetNextPacketSize(&count));
            if (!count) break;
            BYTE* data{};
            DWORD flags{};
            check(input->GetBuffer(&data, &count, &flags, nullptr, nullptr));
            auto pcm = reinterpret_cast<const short*>(data);
            for (UINT32 n = 0; n < count; ++n)
                consume(flags & AUDCLNT_BUFFERFLAGS_SILENT ? 0.f : (pcm[2*n] + pcm[2*n+1]) / 65536.f);
            check(input->ReleaseBuffer(count));
        }
    }
};
}
