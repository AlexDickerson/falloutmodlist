#pragma once

#include <winrt/Windows.Foundation.Collections.h>
#include <winrt/Windows.Media.Control.h>
#include <string_view>

namespace live {
namespace media = winrt::Windows::Media::Control;
using Manager = media::GlobalSystemMediaTransportControlsSessionManager;
using Session = media::GlobalSystemMediaTransportControlsSession;
using State = media::GlobalSystemMediaTransportControlsSessionPlaybackStatus;

inline Session selectSession(const Manager& manager, std::wstring_view id)
{
    Session found{nullptr};
    for (auto session : manager.GetSessions()) {
        if (id != session.SourceAppUserModelId()) continue;
        if (found) return nullptr;
        found = session;
    }
    return found;
}

inline bool command(const Session& session, bool play)
{
    auto controls = session.GetPlaybackInfo().Controls();
    return play ? controls.IsPlayEnabled() && session.TryPlayAsync().get()
                : controls.IsPauseEnabled() && session.TryPauseAsync().get();
}
}
