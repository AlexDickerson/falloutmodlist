#pragma once

#include "../../f4se/plugins/live-radio/src/Media.h"
#include <winrt/Windows.Media.h>
#include <SystemMediaTransportControlsInterop.h>
#include <shellapi.h>
#include <shobjidl.h>
#include <atomic>
#include <thread>

inline int controls(int argc, wchar_t** argv)
{
    using namespace live;
    std::wstring_view action = argv[1];
    if (argc == 3 && action == L"open") {
        std::wstring_view link = argv[2];
        if (!link.starts_with(L"spotify:playlist:")) return 2;
        auto id = link.substr(17);
        if (id.size() != 22 || id.find_first_not_of(
            L"abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789") != id.npos) return 2;
        return INT_PTR(ShellExecuteW(nullptr, L"open", argv[2], nullptr, nullptr, SW_SHOWNORMAL)) > 32 ? 0 : 1;
    }
    auto manager = Manager::RequestAsync().get();
    if (argc == 3) {
        auto session = selectSession(manager, argv[2]);
        if (!session) return 1;
        if (action == L"state") {
            printf("state=%d\n", int(session.GetPlaybackInfo().PlaybackStatus()));
            return 0;
        }
        if (action == L"pause" || action == L"play") return command(session, action == L"play") ? 0 : 1;
    }
    if (argc != 2 || (action != L"selftest" && action != L"serve")) return 2;

    using namespace winrt::Windows::Media;
    auto id = L"Live.Radio.Probe." + std::to_wstring(GetCurrentProcessId());
    check(SetCurrentProcessExplicitAppUserModelID(id.c_str()));
    auto window = CreateWindowW(L"STATIC", L"Probe", WS_POPUP, 0, 0, 1, 1, nullptr, nullptr, nullptr, nullptr);
    if (!window) return 1;
    auto interop = winrt::get_activation_factory<SystemMediaTransportControls, ISystemMediaTransportControlsInterop>();
    SystemMediaTransportControls smtc{nullptr};
    check(interop->GetForWindow(window, winrt::guid_of<SystemMediaTransportControls>(), winrt::put_abi(smtc)));
    std::atomic<bool> playing{true};
    auto token = smtc.ButtonPressed([&](auto, auto args) {
        if (args.Button() == SystemMediaTransportControlsButton::Pause) playing = false;
        if (args.Button() == SystemMediaTransportControlsButton::Play) playing = true;
    });
    smtc.IsEnabled(true);
    smtc.IsPlayEnabled(true);
    smtc.IsPauseEnabled(true);
    auto display = smtc.DisplayUpdater();
    display.Type(MediaPlaybackType::Music);
    display.MusicProperties().Title(id);
    display.Update();
    smtc.PlaybackStatus(MediaPlaybackStatus::Playing);
    Player player;
    std::atomic<int> result{-1};
    std::thread worker([&] {
        try {
            if (action == L"serve") {
                printf("PID=%lu Session=Live.Radio.Probe.%lu (two minutes)\n",
                    GetCurrentProcessId(), GetCurrentProcessId());
                fflush(stdout);
                Sleep(120000);
                result = 0;
                return;
            }
            winrt::init_apartment();
            Sleep(800);
            auto session = selectSession(manager, id);
            if (!session || session.TryGetMediaPropertiesAsync().get().Title() != id) {
                puts("private session missing");
                result = 1;
                return;
            }
            for (bool play : {false, true}) {
                auto state = session.GetPlaybackInfo().PlaybackStatus();
                printf("state=%d\n", int(state));
                if (state != (play ? State::Paused : State::Playing) || !command(session, play)) {
                    result = 1;
                    return;
                }
                Sleep(500);
            }
            result = session.GetPlaybackInfo().PlaybackStatus() == State::Playing ? 0 : 1;
        } catch (...) { result = 1; }
    });
    bool previous = true;
    while (result < 0) {
        MSG msg;
        while (PeekMessageW(&msg, nullptr, 0, 0, PM_REMOVE)) DispatchMessageW(&msg);
        bool active = playing;
        if (active != previous) {
            smtc.PlaybackStatus(active ? MediaPlaybackStatus::Playing : MediaPlaybackStatus::Paused);
            printf("playing=%d\n", int(active));
            previous = active;
        }
        player.fill(active ? 801 : 0);
        Sleep(5);
    }
    worker.join();
    smtc.ButtonPressed(token);
    smtc.IsEnabled(false);
    DestroyWindow(window);
    printf("result=%d\n", result.load());
    return result;
}
