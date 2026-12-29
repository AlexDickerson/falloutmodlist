#include "../../f4se/plugins/live-radio/src/Capture.h"
#include <cmath>
#include <cstdio>
#include <string>
#include <algorithm>

using namespace live;

struct Player {
    ComPtr<IMMDeviceEnumerator> devices;
    ComPtr<IMMDevice> speaker;
    ComPtr<IAudioClient> client;
    ComPtr<IAudioRenderClient> output;
    ComPtr<ISimpleAudioVolume> volume;
    UINT32 capacity{};
    double phase{};
    Player()
    {
        check(CoCreateInstance(__uuidof(MMDeviceEnumerator), nullptr, CLSCTX_ALL, IID_PPV_ARGS(&devices)));
        check(devices->GetDefaultAudioEndpoint(eRender, eMultimedia, &speaker));
        check(speaker->Activate(__uuidof(IAudioClient), CLSCTX_ALL, nullptr, &client));
        GUID session{};
        check(CoCreateGuid(&session));
        auto fmt = stereo();
        check(client->Initialize(AUDCLNT_SHAREMODE_SHARED, AUDCLNT_STREAMFLAGS_NOPERSIST |
            AUDCLNT_STREAMFLAGS_AUTOCONVERTPCM, 500000, 0, &fmt, &session));
        check(client->GetService(IID_PPV_ARGS(&output)));
        check(client->GetService(IID_PPV_ARGS(&volume)));
        check(client->GetBufferSize(&capacity));
        check(client->Start());
    }

    void fill(int hz)
    {
        UINT32 pending{};
        check(client->GetCurrentPadding(&pending));
        auto frames = capacity - pending;
        if (!frames) return;
        BYTE* bytes{};
        check(output->GetBuffer(frames, &bytes));
        auto pcm = reinterpret_cast<short*>(bytes);
        for (UINT32 i = 0; i < frames; ++i) {
            phase += 6.283185307 * hz / 48000;
            pcm[2*i] = pcm[2*i+1] = hz ? short(64 * sin(phase)) : 0;
        }
        check(output->ReleaseBuffer(frames, 0));
    }
};

void measure(Capture& capture, const char* label, int duration, Player* player = nullptr, int hz = 0)
{
    auto start = GetTickCount64();
    int first = -1;
    float peak{};
    int crossings{}, frames{};
    float last{};
    while (GetTickCount64() - start < DWORD(duration)) {
        if (player) player->fill(hz);
        capture.poll(5, [&](float sample) {
            auto elapsed = int(GetTickCount64() - start);
            if (first < 0 && fabs(sample) > .0005) first = elapsed;
            if (elapsed < 200) return;
            peak = std::max(peak, std::abs(sample));
            crossings += last <= 0 && sample > 0;
            last = sample;
            ++frames;
        });
    }
    printf("%s first_ms=%d peak_pcm=%.1f approx_hz=%.0f frames=%d\n",
        label, first, peak*32768, peak * 32768 > 2 && frames ? crossings*48000./frames : 0., frames);
}

struct Child {
    PROCESS_INFORMATION info{};
    Child()
    {
        wchar_t exe[MAX_PATH]{};
        if (GetModuleFileNameW(nullptr, exe, MAX_PATH) >= MAX_PATH) throw E_FAIL;
        wchar_t args[] = L"probe child";
        STARTUPINFOW startup{sizeof(startup)};
        if (!CreateProcessW(exe, args, nullptr, nullptr, FALSE, 0, nullptr, nullptr, &startup, &info))
            throw E_FAIL;
    }
    void finish()
    {
        if (WaitForSingleObject(info.hProcess, 4000) != WAIT_OBJECT_0) throw E_FAIL;
        DWORD code{};
        if (!GetExitCodeProcess(info.hProcess, &code) || code) throw E_FAIL;
    }
    ~Child() { CloseHandle(info.hThread); CloseHandle(info.hProcess); }
};

void test()
{
    Capture tree(GetCurrentProcessId());
    {
        Player p;
        measure(tree, "playing", 800, &p, 801);
        check(p.volume->SetMute(TRUE, nullptr));
        measure(tree, "mute", 800, &p, 801);
        check(p.volume->SetMute(FALSE, nullptr));
        check(p.volume->SetMasterVolume(0, nullptr));
        measure(tree, "zero", 800, &p, 801);
        check(p.volume->SetMasterVolume(1, nullptr));
        check(p.client->Stop());
        measure(tree, "pause", 600);
        check(p.client->Start());
        measure(tree, "resume", 800, &p, 801);
        measure(tree, "switch", 800, &p, 1207);
    }
    Child one;
    Capture old(one.info.dwProcessId);
    measure(tree, "descendant", 800);
    measure(old, "direct", 600);
    one.finish();
    measure(old, "ended", 400);
    Child two;
    measure(old, "old PID after restart", 600);
    Capture fresh(two.info.dwProcessId);
    measure(fresh, "new PID", 800);
    two.finish();
}

#include "Controls.h"

int wmain(int argc, wchar_t** argv)
try {
    winrt::init_apartment();
    if (argc == 2 && std::wstring(argv[1]) == L"child") {
        Player p;
        auto start = GetTickCount64();
        while (GetTickCount64() - start < 2400) {
            p.fill(983);
            Sleep(5);
        }
    } else if (argc == 1) test();
    else return controls(argc, argv);
    winrt::uninit_apartment();
    return 0;
} catch (const winrt::hresult_error& error) {
    return int(error.code());
} catch (HRESULT hr) {
    printf("failed %08lx\n", hr);
    return 1;
}
