#include "Worker.h"

#ifndef NOMINMAX
#    define NOMINMAX
#endif
#include "Capture.h"
#include "Media.h"
#include <atomic>
#include <memory>
#include <string>

namespace live {
namespace {
std::atomic<Gains> levels{};
static_assert(std::atomic<Gains>::is_always_lock_free);
std::atomic<ULONGLONG> updated{};

Gains current()
{
    return GetTickCount64() - updated.load() < 250 ? levels.load() : Gains{};
}

std::wstring setting(const wchar_t* key)
{
    wchar_t value[512]{};
    auto length = GetPrivateProfileStringW(L"Radio", key, L"", value, 512,
        L".\\Data\\F4SE\\Plugins\\LiveRadio.ini");
    if (length >= 511) throw E_INVALIDARG;
    return value;
}

unsigned number(const wchar_t* key, int base)
{
    auto value = setting(key);
    size_t end{};
    auto n = std::stoul(value, &end, base);
    if (end != value.size() || !n) throw E_INVALIDARG;
    return n;
}

struct Output {
    ComPtr<IAudioClient> client;
    ComPtr<IAudioRenderClient> render;
    UINT32 capacity{};
    double phase{};

    Output()
    {
        ComPtr<IMMDeviceEnumerator> devices;
        ComPtr<IMMDevice> speaker;
        check(CoCreateInstance(__uuidof(MMDeviceEnumerator), nullptr, CLSCTX_ALL, IID_PPV_ARGS(&devices)));
        check(devices->GetDefaultAudioEndpoint(eRender, eMultimedia, &speaker));
        check(speaker->Activate(__uuidof(IAudioClient), CLSCTX_ALL, nullptr, &client));
        auto format = stereo();
        check(client->Initialize(AUDCLNT_SHAREMODE_SHARED, AUDCLNT_STREAMFLAGS_AUTOCONVERTPCM,
            400000, 0, &format, nullptr));
        check(client->GetService(IID_PPV_ARGS(&render)));
        check(client->GetBufferSize(&capacity));
        check(client->Start());
    }

    void fill(Gains gains, Buffer* source)
    {
        UINT32 queued{};
        check(client->GetCurrentPadding(&queued));
        auto count = capacity - queued;
        if (!count) return;
        BYTE* bytes{};
        check(render->GetBuffer(count, &bytes));
        auto pcm = reinterpret_cast<short*>(bytes);
        for (UINT32 i = 0; i < count; ++i) {
            float sample = source ? source->next() * 8192.f : float(std::sin(phase)) * 500.f;
            phase = std::fmod(phase + 6.283185307 * 397 / 48000, 6.283185307);
            pcm[2*i] = short(sample * gains.left);
            pcm[2*i+1] = short(sample * gains.right);
        }
        check(render->ReleaseBuffer(count, 0));
    }

    ~Output() { if (client) client->Stop(); }
};

struct Source {
    DWORD pid = number(L"PID", 10);
    std::wstring id = setting(L"Session");
    winrt::handle process{OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION | SYNCHRONIZE, FALSE, pid)};
    Session session{nullptr};
    std::unique_ptr<Capture> capture;
    Buffer buffer;

    Source()
    {
        wchar_t path[1024]{};
        DWORD length = 1024;
        if (!process || pid == GetCurrentProcessId() || id.empty() ||
            !QueryFullProcessImageNameW(process.get(), 0, path, &length)) throw E_INVALIDARG;
        auto name = wcsrchr(path, L'\\');
        if (!name || _wcsicmp(name + 1, setting(L"Executable").c_str())) throw E_INVALIDARG;
        session = selectSession(Manager::RequestAsync().get(), id);
        if (!session) throw E_FAIL;
        auto info = session.GetPlaybackInfo();
        if (info.PlaybackStatus() != State::Paused &&
            (info.PlaybackStatus() != State::Playing || !info.Controls().IsPauseEnabled())) throw E_FAIL;
        capture = std::make_unique<Capture>(pid);
    }

    void start()
    {
        if (session.GetPlaybackInfo().PlaybackStatus() == State::Paused && !command(session, true))
            throw E_FAIL;
    }

    void pump()
    {
        if (WaitForSingleObject(process.get(), 0) != WAIT_TIMEOUT) throw E_FAIL;
        capture->poll(4, [&](float sample) { buffer.push(sample); });
    }

    ~Source()
    {
        capture.reset();
        try {
            if (session.GetPlaybackInfo().PlaybackStatus() != State::Paused && !command(session, false))
                unavailable();
        } catch (...) { unavailable(); }
    }
};
}

void publish(Gains gains)
{
    levels.store(gains);
    updated.store(GetTickCount64());
}

void run()
try {
    using Version = LONG (WINAPI*)(OSVERSIONINFOW*);
    auto version = reinterpret_cast<Version>(GetProcAddress(GetModuleHandleW(L"ntdll.dll"), "RtlGetVersion"));
    OSVERSIONINFOW os{sizeof(os)};
    if (!version || version(&os) != 0 || os.dwBuildNumber < 20348) throw E_FAIL;
    auto reference = number(L"Reference", 16);
    auto mode = setting(L"Source");
    bool loopback = mode == L"capture";
    if (!mode.empty() && mode != L"tone" && !loopback) throw E_INVALIDARG;

    winrt::init_apartment();
    std::unique_ptr<Source> source;
    std::unique_ptr<Output> output;
    ULONGLONG next{};
    for (;;) {
        if (GetTickCount64() >= next) {
            sampleGame(reference);
            next = GetTickCount64() + 33;
        }
        if (!current()) {
            output.reset();
            source.reset();
            Sleep(10);
            continue;
        }
        if (!output) {
            output = std::make_unique<Output>();
            if (loopback) {
                source = std::make_unique<Source>();
                if (current()) source->start();
            }
        }
        if (source) source->pump();
        else Sleep(4);
        if (auto gains = current()) output->fill(gains, source ? &source->buffer : nullptr);
    }
} catch (...) { unavailable(); }
}
