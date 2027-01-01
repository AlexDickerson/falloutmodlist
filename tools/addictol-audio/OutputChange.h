// 2027-01-01. Addictol Audio Switch revision, GPL-3.0 with upstream exceptions.
#pragma once
#include <atomic>
#include <cstdint>

namespace Addictol::audioSwitchDetail
{
    // Producers never query COM, log, allocate, or wait. Only the audio loop
    // touches the remaining state. A retry cannot erase a fresh notification.
    struct OutputChange
    {
        static constexpr std::uint32_t changed = 1, lost = 2;
        std::atomic<std::uint32_t> events{};
        std::uint64_t due{};
        unsigned attempts{};
        unsigned retired{};
        bool forced{};
        bool reported{};

        void Notify(bool force) noexcept
        {
            events.fetch_or(force ? lost : changed, std::memory_order_release);
        }

        bool Poll(std::uint64_t now) noexcept
        {
            auto bits = events.exchange(0, std::memory_order_acquire);
            if (!bits)
                return false;
            forced = forced || (bits & lost);
            due = now + 200;
            attempts = 0;
            reported = false;
            return true;
        }

        bool Ready(std::uint64_t now) const noexcept { return due && now >= due; }

        void Retry(std::uint64_t now) noexcept
        {
            forced = true;
            due = now + (attempts < 5 ? (1000ULL << attempts) : 30000ULL);
            if (attempts < 5)
                ++attempts;
        }

        void Finish() noexcept
        {
            due = attempts = retired = 0;
            forced = reported = false;
        }
    };

    template<class Flags, class Manager>
    unsigned RetireSounds(Manager* manager) noexcept
    {
        unsigned count = 0;
        for (auto& [id, sound] : manager->soundMap) {
            if (!sound)
                continue;
            // The manager owns each voice. Never dispatch StopImpl into the
            // invalidated XAudio engine, even for a previously prepared sound.
            if (!sound->flags.all(Flags::kRetire))
                ++count;
            sound->flags.reset(Flags::kFading);
            sound->flags.set(Flags::kRetire);
        }
        return count;
    }
}
